"""
Clinical interpretation engine for microbiome abundance data.

This module provides functions for:
- Normalization of taxonomic abundance data
- Detection of pathogenic species
- Dysbiosis assessment
- Generation of clinical decision flags
"""

from typing import Dict, List, Tuple, Optional
import json
import logging
import pandas as pd
import numpy as np
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Reference database of clinically relevant organisms
PATHOGENIC_SPECIES = {
    "Clostridioides difficile": {
        "risk_level": "high",
        "detection_threshold": 0.01,  # 1% abundance
        "clinical_note": "Toxigenic strain can cause severe diarrhea and pseudomembranous colitis",
    },
    "Clostridium botulinum": {
        "risk_level": "high",
        "detection_threshold": 0.001,
        "clinical_note": "Produces botulinum toxin; risk of infant botulism",
    },
    "Staphylococcus aureus": {
        "risk_level": "medium",
        "detection_threshold": 0.005,
        "clinical_note": "MRSA strains may indicate antibiotic resistance issues",
    },
    "Salmonella": {
        "risk_level": "medium",
        "detection_threshold": 0.005,
        "clinical_note": "Potential enteric pathogen; increased diarrheal risk",
    },
    "Campylobacter jejuni": {
        "risk_level": "medium",
        "detection_threshold": 0.005,
        "clinical_note": "Associated with post-infectious IBS and Guillain-Barré syndrome",
    },
}

# Beneficial genus markers (dysbiosis detection)
BENEFICIAL_GENERA = ["Faecalibacterium", "Roseburia", "Akkermansia"]

# Dysbiosis thresholds
DYSBIOSIS_CONFIG = {
    "low_diversity_threshold": 100,  # Shannon index threshold
    "beneficial_abundance_threshold": 0.1,  # <10% of beneficial taxa = dysbiosis
}


class MicrobiomeInterpreter:
    """
    Interprets microbiome abundance data and generates clinical insights.

    Attributes:
        abundance_data: DataFrame with taxa as rows and samples as columns
        metadata: Optional metadata dictionary
        audit_trail: List of processing steps for reproducibility
    """

    def __init__(self, abundance_df: pd.DataFrame, metadata: Optional[Dict] = None):
        """
        Initialize the interpreter with abundance data.

        Args:
            abundance_df: DataFrame where rows are taxa (full lineage) and columns are samples
            metadata: Optional dictionary with sample metadata (e.g., age, diagnosis)
        """
        self.abundance_data = abundance_df.copy()
        self.metadata = metadata or {}
        self.audit_trail = [
            {
                "timestamp": datetime.now().isoformat(),
                "action": "initialization",
                "details": f"Loaded {len(abundance_df)} taxa across {len(abundance_df.columns)} samples",
            }
        ]
        logger.info(f"Initialized MicrobiomeInterpreter with {len(abundance_df)} taxa")

    def normalize_abundance(self, method: str = "clr") -> pd.DataFrame:
        """
        Normalize abundance data using the specified method.

        Args:
            method: Normalization method - 'clr' (centered log-ratio) or 'relative' (0-1)

        Returns:
            Normalized abundance DataFrame
        """
        if method == "relative":
            # Convert to relative abundance (0-1)
            normalized = self.abundance_data.div(
                self.abundance_data.sum(axis=0), axis=1
            )
            self.audit_trail.append(
                {
                    "timestamp": datetime.now().isoformat(),
                    "action": "normalize_abundance",
                    "method": "relative",
                }
            )
        elif method == "clr":
            # Centered log-ratio transformation
            # Add pseudocount to avoid log(0)
            pseudocount = 1e-6
            log_data = np.log(self.abundance_data + pseudocount)
            normalized = log_data.sub(log_data.mean(axis=0), axis=1)
            self.audit_trail.append(
                {
                    "timestamp": datetime.now().isoformat(),
                    "action": "normalize_abundance",
                    "method": "clr",
                }
            )
        else:
            raise ValueError(f"Unknown normalization method: {method}")

        logger.info(f"Applied {method} normalization")
        return normalized

    def calculate_diversity(self) -> Dict[str, float]:
        """
        Calculate alpha diversity metrics (Shannon index, Richness).

        Returns:
            Dictionary with diversity metrics for each sample
        """
        diversity_metrics = {}

        # Normalize to relative abundance for diversity calculation
        relative_abundance = self.abundance_data.div(
            self.abundance_data.sum(axis=0), axis=1
        )

        for sample in relative_abundance.columns:
            abundances = relative_abundance[sample]
            abundances = abundances[abundances > 0]  # Remove zeros

            # Shannon index: -sum(p * log(p))
            shannon = -np.sum(abundances * np.log(abundances))

            # Richness (number of non-zero taxa)
            richness = np.sum(abundances > 0)

            diversity_metrics[sample] = {
                "shannon_index": float(shannon),
                "richness": int(richness),
                "is_low_diversity": shannon
                < DYSBIOSIS_CONFIG["low_diversity_threshold"],
            }

        self.audit_trail.append(
            {
                "timestamp": datetime.now().isoformat(),
                "action": "calculate_diversity",
                "samples_analyzed": len(diversity_metrics),
            }
        )

        logger.info(f"Calculated diversity for {len(diversity_metrics)} samples")
        return diversity_metrics

    def detect_pathogens(
        self, sample: str, threshold_override: Optional[float] = None
    ) -> List[Dict]:
        """
        Detect presence of clinically relevant pathogenic organisms.

        Args:
            sample: Sample name (column in abundance_data)
            threshold_override: Optional override for detection threshold (0-1)

        Returns:
            List of detected pathogens with metadata
        """
        if sample not in self.abundance_data.columns:
            raise ValueError(f"Sample {sample} not found in abundance data")

        # Normalize to relative abundance
        relative = self.abundance_data[sample] / self.abundance_data[sample].sum()

        detected_pathogens = []

        for taxon, abundance in relative.items():
            # Check if taxon matches any known pathogenic species (simple string matching)
            for pathogen, pathogen_info in PATHOGENIC_SPECIES.items():
                threshold = threshold_override or pathogen_info["detection_threshold"]

                # Match both individual words (genus and species can be separated in the taxonomy)
                pathogen_lower = pathogen.lower()
                taxon_lower = taxon.lower()

                # Check if all words in pathogen name appear in the taxon
                pathogen_words = pathogen_lower.split()
                all_words_present = all(word in taxon_lower for word in pathogen_words)

                if all_words_present and abundance >= threshold:
                    detected_pathogens.append(
                        {
                            "organism": pathogen,
                            "detected_taxon": taxon,
                            "abundance": float(abundance),
                            "abundance_percent": float(abundance * 100),
                            "risk_level": pathogen_info["risk_level"],
                            "clinical_note": pathogen_info["clinical_note"],
                        }
                    )

        self.audit_trail.append(
            {
                "timestamp": datetime.now().isoformat(),
                "action": "detect_pathogens",
                "sample": sample,
                "pathogens_detected": len(detected_pathogens),
            }
        )

        logger.info(f"Detected {len(detected_pathogens)} pathogens in sample {sample}")
        return detected_pathogens

    def assess_dysbiosis(self, sample: str) -> Dict:
        """
        Assess dysbiosis based on diversity and beneficial taxa abundance.

        Args:
            sample: Sample name (column in abundance_data)

        Returns:
            Dictionary with dysbiosis assessment
        """
        if sample not in self.abundance_data.columns:
            raise ValueError(f"Sample {sample} not found in abundance data")

        # Calculate diversity
        diversity = self.calculate_diversity()
        shannon = diversity[sample]["shannon_index"]

        # Calculate beneficial taxa abundance
        relative = self.abundance_data[sample] / self.abundance_data[sample].sum()
        beneficial_abundance = 0.0

        for taxon, abundance in relative.items():
            for beneficial_genus in BENEFICIAL_GENERA:
                if beneficial_genus.lower() in taxon.lower():
                    beneficial_abundance += abundance

        # Determine dysbiosis status
        is_dysbiotic = (
            shannon < DYSBIOSIS_CONFIG["low_diversity_threshold"]
            or beneficial_abundance < DYSBIOSIS_CONFIG["beneficial_abundance_threshold"]
        )

        dysbiosis_score = (
            1 - shannon / DYSBIOSIS_CONFIG["low_diversity_threshold"]
        ) * 0.5 + (1 - beneficial_abundance) * 0.5
        dysbiosis_score = np.clip(dysbiosis_score, 0, 1)

        assessment = {
            "sample": sample,
            "is_dysbiotic": bool(is_dysbiotic),
            "dysbiosis_score": float(dysbiosis_score),  # 0-1, higher = more dysbiotic
            "shannon_index": float(shannon),
            "beneficial_taxa_abundance": float(beneficial_abundance),
            "beneficial_taxa_percent": float(beneficial_abundance * 100),
            "recommendation": "Consider probiotic intervention"
            if is_dysbiotic
            else "No dysbiosis detected",
        }

        self.audit_trail.append(
            {
                "timestamp": datetime.now().isoformat(),
                "action": "assess_dysbiosis",
                "sample": sample,
                "is_dysbiotic": is_dysbiotic,
            }
        )

        logger.info(f"Dysbiosis assessment for {sample}: dysbiotic={is_dysbiotic}")
        return assessment

    def generate_clinical_report(self, sample: str) -> Dict:
        """
        Generate a comprehensive clinical report for a sample.

        Args:
            sample: Sample name (column in abundance_data)

        Returns:
            Dictionary with complete clinical interpretation
        """
        if sample not in self.abundance_data.columns:
            raise ValueError(f"Sample {sample} not found in abundance data")

        # Gather all analyses
        diversity = self.calculate_diversity()[sample]
        pathogens = self.detect_pathogens(sample)
        dysbiosis = self.assess_dysbiosis(sample)

        # Determine overall risk level
        risk_level = "low"
        if any(p["risk_level"] == "high" for p in pathogens):
            risk_level = "high"
        elif (
            any(p["risk_level"] == "medium" for p in pathogens)
            or dysbiosis["is_dysbiotic"]
        ):
            risk_level = "medium"

        report = {
            "sample": sample,
            "analysis_timestamp": datetime.now().isoformat(),
            "overall_risk_level": risk_level,
            "diversity": diversity,
            "dysbiosis_assessment": dysbiosis,
            "detected_pathogens": pathogens,
            "clinical_summary": self._generate_summary(diversity, dysbiosis, pathogens),
            "audit_trail": self.audit_trail,
        }

        logger.info(
            f"Generated clinical report for {sample} with risk level: {risk_level}"
        )
        return report

    @staticmethod
    def _generate_summary(
        diversity: Dict, dysbiosis: Dict, pathogens: List[Dict]
    ) -> str:
        """Generate a human-readable clinical summary."""
        summary_lines = []

        # Diversity summary
        if diversity["is_low_diversity"]:
            summary_lines.append(
                f"Low microbial diversity detected (Shannon={diversity['shannon_index']:.2f})"
            )

        # Pathogen summary
        if pathogens:
            high_risk = [p for p in pathogens if p["risk_level"] == "high"]
            if high_risk:
                pathogens_str = ", ".join([p["organism"] for p in high_risk])
                summary_lines.append(f"HIGH RISK PATHOGENS DETECTED: {pathogens_str}")

            medium_risk = [p for p in pathogens if p["risk_level"] == "medium"]
            if medium_risk:
                pathogens_str = ", ".join([p["organism"] for p in medium_risk])
                summary_lines.append(f"Medium-risk pathogens detected: {pathogens_str}")

        # Dysbiosis summary
        if dysbiosis["is_dysbiotic"]:
            summary_lines.append(
                f"Dysbiosis detected (score: {dysbiosis['dysbiosis_score']:.2f}). {dysbiosis['recommendation']}"
            )
        else:
            summary_lines.append(
                "Microbiome composition appears healthy with adequate beneficial taxa."
            )

        return (
            " | ".join(summary_lines) if summary_lines else "No significant findings."
        )
