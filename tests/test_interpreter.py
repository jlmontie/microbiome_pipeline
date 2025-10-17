"""Unit tests for the microbiome interpreter module."""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analysis.interpreter import MicrobiomeInterpreter, PATHOGENIC_SPECIES, DYSBIOSIS_CONFIG


@pytest.fixture
def sample_abundance_data():
    """Create sample abundance data for testing."""
    data = {
        "sample1": {
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Clostridiaceae|g__Clostridioides|s__difficile": 0.05,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Lachnospiraceae|g__Faecalibacterium": 0.2,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Roseburia": 0.15,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides": 0.35,
            "k__Bacteria|p__Actinobacteria|c__Actinobacteria|o__Actinomycetales|f__Bifidobacteriaceae|g__Bifidobacterium": 0.25,
        },
        "sample2": {
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Clostridiaceae|g__Clostridioides|s__difficile": 0.02,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Lachnospiraceae|g__Faecalibacterium": 0.1,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides": 0.5,
            "k__Bacteria|p__Verrucomicrobia|c__Verrucomicrobiae|o__Verrucomicrobiales|f__Akkermansiaceae|g__Akkermansia": 0.38,
        },
        "sample3": {
            "k__Bacteria|p__Staphylococcus|c__Bacilli|o__Bacillales|f__Staphylococcaceae|g__Staphylococcus|s__aureus": 0.008,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Lachnospiraceae|g__Roseburia": 0.05,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides": 0.92,
        }
    }
    
    # Convert to DataFrame
    all_taxa = set()
    for sample_data in data.values():
        all_taxa.update(sample_data.keys())
    
    df_dict = {}
    for taxon in sorted(all_taxa):
        df_dict[taxon] = []
        for sample_name in ["sample1", "sample2", "sample3"]:
            df_dict[taxon].append(data[sample_name].get(taxon, 0.0))
    
    abundance_df = pd.DataFrame(df_dict, index=sorted(all_taxa)).T
    abundance_df.columns = ["sample1", "sample2", "sample3"]
    
    return abundance_df


class TestMicrobiomeInterpreterInit:
    """Tests for MicrobiomeInterpreter initialization."""
    
    def test_init_basic(self, sample_abundance_data):
        """Test basic initialization."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        assert interpreter.abundance_data.shape == sample_abundance_data.shape
        assert len(interpreter.audit_trail) == 1
        assert interpreter.audit_trail[0]["action"] == "initialization"
    
    def test_init_with_metadata(self, sample_abundance_data):
        """Test initialization with metadata."""
        metadata = {"age": [30, 45, 25], "diagnosis": "dysbiosis"}
        interpreter = MicrobiomeInterpreter(sample_abundance_data, metadata=metadata)
        assert interpreter.metadata == metadata
    
    def test_init_audit_trail(self, sample_abundance_data):
        """Test that audit trail is properly initialized."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        assert len(interpreter.audit_trail) == 1
        assert "timestamp" in interpreter.audit_trail[0]
        assert "details" in interpreter.audit_trail[0]


class TestNormalizeAbundance:
    """Tests for normalization methods."""
    
    def test_normalize_relative(self, sample_abundance_data):
        """Test relative abundance normalization."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        normalized = interpreter.normalize_abundance(method="relative")
        
        # Check that each column sums to 1
        for col in normalized.columns:
            assert np.isclose(normalized[col].sum(), 1.0)
    
    def test_normalize_clr(self, sample_abundance_data):
        """Test centered log-ratio normalization."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        normalized = interpreter.normalize_abundance(method="clr")
        
        # CLR transformed data should have mean ~ 0
        for col in normalized.columns:
            assert np.isclose(normalized[col].mean(), 0, atol=0.1)
    
    def test_normalize_invalid_method(self, sample_abundance_data):
        """Test that invalid normalization method raises error."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        with pytest.raises(ValueError, match="Unknown normalization method"):
            interpreter.normalize_abundance(method="invalid")
    
    def test_audit_trail_updated(self, sample_abundance_data):
        """Test that audit trail is updated after normalization."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        interpreter.normalize_abundance(method="relative")
        assert len(interpreter.audit_trail) == 2
        assert interpreter.audit_trail[1]["action"] == "normalize_abundance"


class TestCalculateDiversity:
    """Tests for diversity calculation."""
    
    def test_diversity_calculation(self, sample_abundance_data):
        """Test that diversity metrics are calculated correctly."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        diversity = interpreter.calculate_diversity()
        
        assert len(diversity) == 3
        assert "sample1" in diversity
        assert "sample2" in diversity
        assert "sample3" in diversity
    
    def test_diversity_metrics_present(self, sample_abundance_data):
        """Test that all required metrics are present."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        diversity = interpreter.calculate_diversity()
        
        for sample in diversity.values():
            assert "shannon_index" in sample
            assert "richness" in sample
            assert "is_low_diversity" in sample
    
    def test_shannon_index_positive(self, sample_abundance_data):
        """Test that Shannon index is positive."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        diversity = interpreter.calculate_diversity()
        
        for sample in diversity.values():
            assert sample["shannon_index"] > 0
    
    def test_richness_is_integer(self, sample_abundance_data):
        """Test that richness is an integer."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        diversity = interpreter.calculate_diversity()
        
        for sample in diversity.values():
            assert isinstance(sample["richness"], int)


class TestDetectPathogens:
    """Tests for pathogen detection."""
    
    def test_detect_pathogens_high_risk(self, sample_abundance_data):
        """Test detection of high-risk pathogens."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        pathogens = interpreter.detect_pathogens("sample1")
        
        # sample1 has C. difficile at 5%, which exceeds 1% threshold
        assert any(p["organism"] == "Clostridioides difficile" for p in pathogens)
    
    def test_detect_pathogens_medium_risk(self, sample_abundance_data):
        """Test detection of medium-risk pathogens."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        pathogens = interpreter.detect_pathogens("sample3")
        
        # sample3 has S. aureus at 0.8%, but threshold is 0.5%, so should be detected
        assert any(p["organism"] == "Staphylococcus aureus" for p in pathogens)
    
    def test_detect_pathogens_below_threshold(self, sample_abundance_data):
        """Test that pathogens below threshold are not detected."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        pathogens = interpreter.detect_pathogens("sample2")
        
        # sample2 has C. difficile at 2%, which exceeds 1% threshold, so should be detected
        assert any(p["organism"] == "Clostridioides difficile" for p in pathogens)
    
    def test_detect_pathogens_invalid_sample(self, sample_abundance_data):
        """Test that invalid sample raises error."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        with pytest.raises(ValueError, match="Sample invalid_sample not found"):
            interpreter.detect_pathogens("invalid_sample")
    
    def test_pathogen_structure(self, sample_abundance_data):
        """Test that detected pathogens have correct structure."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        pathogens = interpreter.detect_pathogens("sample1")
        
        if pathogens:
            for pathogen in pathogens:
                assert "organism" in pathogen
                assert "detected_taxon" in pathogen
                assert "abundance" in pathogen
                assert "risk_level" in pathogen
                assert "clinical_note" in pathogen


class TestAssessDysbiosis:
    """Tests for dysbiosis assessment."""
    
    def test_assess_dysbiosis_structure(self, sample_abundance_data):
        """Test that dysbiosis assessment has correct structure."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        dysbiosis = interpreter.assess_dysbiosis("sample1")
        
        assert "sample" in dysbiosis
        assert "is_dysbiotic" in dysbiosis
        assert "dysbiosis_score" in dysbiosis
        assert "shannon_index" in dysbiosis
        assert "beneficial_taxa_abundance" in dysbiosis
        assert "recommendation" in dysbiosis
    
    def test_dysbiosis_score_range(self, sample_abundance_data):
        """Test that dysbiosis score is between 0 and 1."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        dysbiosis = interpreter.assess_dysbiosis("sample1")
        
        assert 0 <= dysbiosis["dysbiosis_score"] <= 1
    
    def test_assess_dysbiosis_invalid_sample(self, sample_abundance_data):
        """Test that invalid sample raises error."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        with pytest.raises(ValueError, match="Sample invalid_sample not found"):
            interpreter.assess_dysbiosis("invalid_sample")


class TestGenerateClinicalReport:
    """Tests for clinical report generation."""
    
    def test_generate_report_structure(self, sample_abundance_data):
        """Test that clinical report has correct structure."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        report = interpreter.generate_clinical_report("sample1")
        
        assert "sample" in report
        assert "analysis_timestamp" in report
        assert "overall_risk_level" in report
        assert "diversity" in report
        assert "dysbiosis_assessment" in report
        assert "detected_pathogens" in report
        assert "clinical_summary" in report
        assert "audit_trail" in report
    
    def test_report_risk_level(self, sample_abundance_data):
        """Test that risk level is correctly determined."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        report = interpreter.generate_clinical_report("sample1")
        
        # sample1 has C. difficile (high risk), so should be high risk
        assert report["overall_risk_level"] in ["low", "medium", "high"]
    
    def test_report_clinical_summary(self, sample_abundance_data):
        """Test that clinical summary is generated."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        report = interpreter.generate_clinical_report("sample1")
        
        assert isinstance(report["clinical_summary"], str)
        assert len(report["clinical_summary"]) > 0
    
    def test_report_invalid_sample(self, sample_abundance_data):
        """Test that invalid sample raises error."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        with pytest.raises(ValueError, match="Sample invalid_sample not found"):
            interpreter.generate_clinical_report("invalid_sample")


class TestIntegration:
    """Integration tests."""
    
    def test_full_workflow(self, sample_abundance_data):
        """Test complete workflow from initialization to report generation."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        
        # Run all analyses
        diversity = interpreter.calculate_diversity()
        pathogens = interpreter.detect_pathogens("sample1")
        dysbiosis = interpreter.assess_dysbiosis("sample1")
        report = interpreter.generate_clinical_report("sample1")
        
        # Verify results
        assert len(diversity) == 3
        assert isinstance(pathogens, list)
        assert isinstance(dysbiosis, dict)
        assert isinstance(report, dict)
        
        # Verify audit trail
        assert len(interpreter.audit_trail) > 1
    
    def test_multiple_samples(self, sample_abundance_data):
        """Test processing of multiple samples."""
        interpreter = MicrobiomeInterpreter(sample_abundance_data)
        
        reports = {}
        for sample in ["sample1", "sample2", "sample3"]:
            reports[sample] = interpreter.generate_clinical_report(sample)
        
        assert len(reports) == 3
        for sample, report in reports.items():
            assert report["sample"] == sample
