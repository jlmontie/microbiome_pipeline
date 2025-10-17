#!/usr/bin/env python3
"""
Generate synthetic mock community abundance data for testing.

This script creates realistic microbiome abundance tables with known composition,
suitable for validation and CI/CD testing.
"""

import argparse
import json
import csv
import numpy as np
from pathlib import Path


# Define mock communities with known taxonomic composition
MOCK_COMMUNITIES = {
    "healthy_gut": {
        "description": "Healthy adult gut microbiome composition",
        "composition": {
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Lachnospiraceae|g__Faecalibacterium|s__prausnitzii": 0.22,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Roseburia|g__Roseburia|s__faecis": 0.12,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides|s__vulgatus": 0.28,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides|s__fragilis": 0.15,
            "k__Bacteria|p__Verrucomicrobia|c__Verrucomicrobiae|o__Verrucomicrobiales|f__Akkermansiaceae|g__Akkermansia|s__muciniphila": 0.08,
            "k__Bacteria|p__Actinobacteria|c__Actinobacteria|o__Actinomycetales|f__Bifidobacteriaceae|g__Bifidobacterium|s__longum": 0.10,
            "k__Bacteria|p__Firmicutes|c__Bacilli|o__Bacillales|f__Bacillaceae|g__Bacillus|s__subtilis": 0.05,
        }
    },
    "dysbiotic": {
        "description": "Dysbiotic microbiome with reduced diversity",
        "composition": {
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Clostridiaceae|g__Clostridioides|s__difficile": 0.45,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides|s__vulgatus": 0.35,
            "k__Bacteria|p__Proteobacteria|c__Gammaproteobacteria|o__Enterobacteriales|f__Enterobacteriaceae|g__Escherichia|s__coli": 0.15,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Lachnospiraceae|g__Faecalibacterium|s__prausnitzii": 0.05,
        }
    },
    "pathogenic": {
        "description": "Microbiome with detected pathogens",
        "composition": {
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Clostridiaceae|g__Clostridioides|s__difficile": 0.08,
            "k__Bacteria|p__Firmicutes|c__Bacilli|o__Bacillales|f__Staphylococcaceae|g__Staphylococcus|s__aureus": 0.02,
            "k__Bacteria|p__Proteobacteria|c__Gammaproteobacteria|o__Enterobacteriales|f__Salmonellaceae|g__Salmonella": 0.01,
            "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales|f__Bacteroidaceae|g__Bacteroides|s__fragilis": 0.25,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Lachnospiraceae|g__Faecalibacterium|s__prausnitzii": 0.15,
            "k__Bacteria|p__Firmicutes|c__Clostridia|o__Clostridiales|f__Roseburia|g__Roseburia|s__faecis": 0.10,
            "k__Bacteria|p__Actinobacteria|c__Actinobacteria|o__Actinomycetales|f__Bifidobacteriaceae|g__Bifidobacterium": 0.39,
        }
    }
}


def generate_mock_abundance_table(num_samples: int = 3, output_format: str = "tsv", output_dir: Path = None) -> dict:
    """
    Generate synthetic mock community abundance table.
    
    Args:
        num_samples: Number of samples to generate
        output_format: Output format ('tsv' or 'json')
        output_dir: Directory to save output files
    
    Returns:
        Dictionary with abundance data
    """
    
    output_dir = output_dir or Path(".")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Create abundance table
    all_taxa = set()
    sample_data = {}
    
    # Generate samples with noise variation
    np.random.seed(42)  # For reproducibility
    
    for sample_idx in range(num_samples):
        # Randomly select mock community composition
        community_type = list(MOCK_COMMUNITIES.keys())[sample_idx % len(MOCK_COMMUNITIES)]
        base_composition = MOCK_COMMUNITIES[community_type]["composition"]
        
        # Add random noise (5-10% variation)
        noise = np.random.normal(1.0, 0.05, len(base_composition))
        noise = np.abs(noise)  # Ensure positive
        
        # Create sample
        sample_name = f"mock_{community_type}_{sample_idx + 1}"
        sample_composition = {}
        
        for taxon, abundance in base_composition.items():
            noisy_abundance = abundance * noise[len(sample_composition)]
            sample_composition[taxon] = max(0, noisy_abundance)
            all_taxa.add(taxon)
        
        # Normalize to sum to 1
        total = sum(sample_composition.values())
        sample_composition = {t: a/total for t, a in sample_composition.items()}
        
        sample_data[sample_name] = sample_composition
    
    # Create abundance table (taxa x samples)
    all_taxa = sorted(all_taxa)
    
    abundance_dict = {
        "taxa": all_taxa,
        "samples": sample_data
    }
    
    # Save outputs
    if output_format.lower() == "tsv":
        # Save as TSV (taxa as rows, samples as columns)
        tsv_path = output_dir / "mock_abundance.tsv"
        
        with open(tsv_path, "w", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            
            # Header
            sample_names = sorted(sample_data.keys())
            writer.writerow(["taxon"] + sample_names)
            
            # Data rows
            for taxon in all_taxa:
                row = [taxon]
                for sample_name in sample_names:
                    abundance = sample_data[sample_name].get(taxon, 0.0)
                    row.append(f"{abundance:.6f}")
                writer.writerow(row)
        
        print(f"✓ Saved TSV abundance table: {tsv_path}")
    
    if output_format.lower() == "json":
        # Save as JSON
        json_path = output_dir / "mock_abundance.json"
        
        output_json = {
            "metadata": {
                "num_taxa": len(all_taxa),
                "num_samples": len(sample_data),
                "data_type": "synthetic_mock_community"
            },
            "data": {
                "taxa": all_taxa,
                "samples": {
                    sample_name: {taxon: float(abundance) 
                                  for taxon, abundance in compositions.items()}
                    for sample_name, compositions in sample_data.items()
                }
            }
        }
        
        with open(json_path, "w") as f:
            json.dump(output_json, f, indent=2)
        
        print(f"✓ Saved JSON abundance table: {json_path}")
    
    return abundance_dict


def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic mock community microbiome data"
    )
    parser.add_argument(
        "--num-samples", 
        type=int, 
        default=3,
        help="Number of samples to generate (default: 3)"
    )
    parser.add_argument(
        "--format",
        choices=["tsv", "json", "both"],
        default="both",
        help="Output format (default: both)"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("."),
        help="Output directory (default: current directory)"
    )
    
    args = parser.parse_args()
    
    # Generate with each format
    formats = ["tsv", "json"] if args.format == "both" else [args.format]
    
    for fmt in formats:
        print(f"\nGenerating {fmt.upper()} mock abundance table...")
        generate_mock_abundance_table(
            num_samples=args.num_samples,
            output_format=fmt,
            output_dir=args.output_dir
        )
    
    print("\n✓ Mock community data generation complete!")
    print(f"  Samples: {args.num_samples}")
    print(f"  Output directory: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
