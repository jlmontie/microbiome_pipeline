"""
Command-line interface for microbiome analysis.

Provides commands for:
- Loading abundance data from TSV
- Running analysis
- Generating reports
"""

import click
import json
import logging
import sys
from pathlib import Path
from typing import Optional

import pandas as pd

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analysis.interpreter import MicrobiomeInterpreter

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@click.group()
def cli():
    """Microbiome Analysis CLI - Clinical interpretation of taxonomic profiles."""
    pass


@cli.command()
@click.argument("abundance_file", type=click.Path(exists=True))
@click.option(
    "--metadata",
    type=click.Path(exists=True),
    default=None,
    help="JSON file with sample metadata",
)
@click.option(
    "--output",
    type=click.Path(),
    default="microbiome_results.json",
    help="Output JSON file",
)
@click.option("--verbose", is_flag=True, help="Verbose logging")
def analyze(abundance_file: str, metadata: Optional[str], output: str, verbose: bool):
    """
    Analyze microbiome abundance data and generate clinical reports.

    ABUNDANCE_FILE should be a TSV file with taxa as rows and samples as columns.
    """
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        # Load abundance data
        click.echo(f"Loading abundance data from {abundance_file}...")
        abundance_df = pd.read_csv(abundance_file, sep="\t", index_col=0)
        click.echo(
            f"Loaded {len(abundance_df)} taxa across {len(abundance_df.columns)} samples"
        )

        # Load metadata if provided
        metadata_dict = None
        if metadata:
            click.echo(f"Loading metadata from {metadata}...")
            with open(metadata, "r") as f:
                metadata_dict = json.load(f)
            click.echo(f"Loaded metadata for {len(metadata_dict)} fields")

        # Initialize interpreter
        click.echo("Initializing microbiome interpreter...")
        interpreter = MicrobiomeInterpreter(abundance_df, metadata=metadata_dict)

        # Generate reports for all samples
        all_results = {}
        click.echo("\nGenerating clinical reports...")
        with click.progressbar(
            abundance_df.columns, label="Processing samples", show_percent=True
        ) as bar:
            for sample in bar:
                all_results[sample] = interpreter.generate_clinical_report(sample)

        # Save results
        click.echo(f"\nSaving results to {output}...")
        with open(output, "w") as f:
            json.dump(all_results, f, indent=2, default=str)

        click.echo(click.style("Analysis complete!", fg="green", bold=True))
        click.echo(f"Results saved to: {output}")

        # Print summary
        click.echo("\nSummary:")
        for sample, report in all_results.items():
            risk = click.style(
                report["overall_risk_level"].upper(),
                fg="red"
                if report["overall_risk_level"] == "high"
                else "yellow"
                if report["overall_risk_level"] == "medium"
                else "green",
            )
            click.echo(f"  {sample}: Risk Level = {risk}")

    except Exception as e:
        click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.argument("abundance_file", type=click.Path(exists=True))
@click.option(
    "--output",
    type=click.Path(),
    default="diversity_metrics.json",
    help="Output JSON file",
)
def diversity(abundance_file: str, output: str):
    """
    Calculate alpha diversity metrics for samples.

    ABUNDANCE_FILE should be a TSV file with taxa as rows and samples as columns.
    """
    try:
        click.echo(f"Loading abundance data from {abundance_file}...")
        abundance_df = pd.read_csv(abundance_file, sep="\t", index_col=0)

        click.echo("Calculating diversity metrics...")
        interpreter = MicrobiomeInterpreter(abundance_df)
        diversity_metrics = interpreter.calculate_diversity()

        click.echo(f"\nSaving diversity metrics to {output}...")
        with open(output, "w") as f:
            json.dump(diversity_metrics, f, indent=2, default=str)

        click.echo(click.style("Complete!", fg="green"))
        click.echo("\nDiversity Summary:")
        for sample, metrics in diversity_metrics.items():
            click.echo(f"  {sample}:")
            click.echo(f"    Shannon Index: {metrics['shannon_index']:.2f}")
            click.echo(f"    Richness: {metrics['richness']}")
            click.echo(f"    Low Diversity: {metrics['is_low_diversity']}")

    except Exception as e:
        click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.argument("abundance_file", type=click.Path(exists=True))
@click.argument("sample_name", type=str)
@click.option(
    "--threshold",
    type=float,
    default=None,
    help="Override pathogen detection threshold",
)
def pathogens(abundance_file: str, sample_name: str, threshold: Optional[float]):
    """
    Detect pathogenic organisms in a sample.

    ABUNDANCE_FILE should be a TSV file with taxa as rows and samples as columns.
    """
    try:
        click.echo(f"Loading abundance data from {abundance_file}...")
        abundance_df = pd.read_csv(abundance_file, sep="\t", index_col=0)

        if sample_name not in abundance_df.columns:
            raise ValueError(f"Sample {sample_name} not found in abundance data")

        click.echo(f"Detecting pathogens in {sample_name}...")
        interpreter = MicrobiomeInterpreter(abundance_df)
        detected = interpreter.detect_pathogens(
            sample_name, threshold_override=threshold
        )

        if detected:
            click.echo(
                click.style(
                    f"\nFound {len(detected)} pathogenic organisms:",
                    fg="red",
                    bold=True,
                )
            )
            for pathogen in detected:
                risk_color = "red" if pathogen["risk_level"] == "high" else "yellow"
                click.echo(
                    f"\n  {click.style(pathogen['organism'], fg=risk_color, bold=True)}"
                )
                click.echo(f"    Risk Level: {pathogen['risk_level'].upper()}")
                click.echo(f"    Abundance: {pathogen['abundance_percent']:.2f}%")
                click.echo(f"    Clinical Note: {pathogen['clinical_note']}")
        else:
            click.echo(click.style("No pathogenic organisms detected.", fg="green"))

    except Exception as e:
        click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.argument("abundance_file", type=click.Path(exists=True))
@click.argument("sample_name", type=str)
def dysbiosis(abundance_file: str, sample_name: str):
    """
    Assess dysbiosis status for a sample.

    ABUNDANCE_FILE should be a TSV file with taxa as rows and samples as columns.
    """
    try:
        click.echo(f"Loading abundance data from {abundance_file}...")
        abundance_df = pd.read_csv(abundance_file, sep="\t", index_col=0)

        if sample_name not in abundance_df.columns:
            raise ValueError(f"Sample {sample_name} not found in abundance data")

        click.echo(f"Assessing dysbiosis for {sample_name}...")
        interpreter = MicrobiomeInterpreter(abundance_df)
        assessment = interpreter.assess_dysbiosis(sample_name)

        status_color = "red" if assessment["is_dysbiotic"] else "green"
        status_text = click.style(
            "DYSBIOTIC" if assessment["is_dysbiotic"] else "HEALTHY",
            fg=status_color,
            bold=True,
        )

        click.echo(f"\nDysbiosis Status: {status_text}")
        click.echo(
            f"  Dysbiosis Score: {assessment['dysbiosis_score']:.2f} (0-1, higher = more dysbiotic)"
        )
        click.echo(f"  Shannon Index: {assessment['shannon_index']:.2f}")
        click.echo(f"  Beneficial Taxa: {assessment['beneficial_taxa_percent']:.2f}%")
        click.echo(f"  Recommendation: {assessment['recommendation']}")

    except Exception as e:
        click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.argument("abundance_file", type=click.Path(exists=True))
@click.option(
    "--metadata",
    type=click.Path(exists=True),
    default=None,
    help="JSON file with sample metadata",
)
@click.option(
    "--sample",
    type=str,
    default=None,
    help="Specific sample to report on (reports all if not specified)",
)
def report(abundance_file: str, metadata: Optional[str], sample: Optional[str]):
    """
    Generate a detailed clinical report for sample(s).

    ABUNDANCE_FILE should be a TSV file with taxa as rows and samples as columns.
    """
    try:
        click.echo(f"Loading abundance data from {abundance_file}...")
        abundance_df = pd.read_csv(abundance_file, sep="\t", index_col=0)

        metadata_dict = None
        if metadata:
            with open(metadata, "r") as f:
                metadata_dict = json.load(f)

        interpreter = MicrobiomeInterpreter(abundance_df, metadata=metadata_dict)

        samples_to_report = [sample] if sample else abundance_df.columns

        for s in samples_to_report:
            click.echo(f"\n{'='*60}")
            click.echo(f"Clinical Report: {s}")
            click.echo(f"{'='*60}")

            report_data = interpreter.generate_clinical_report(s)

            # Risk level
            risk_color = (
                "red"
                if report_data["overall_risk_level"] == "high"
                else "yellow"
                if report_data["overall_risk_level"] == "medium"
                else "green"
            )
            click.echo(
                f"\nRisk Level: {click.style(report_data['overall_risk_level'].upper(), fg=risk_color, bold=True)}"
            )

            # Clinical summary
            click.echo(f"\nClinical Summary:\n  {report_data['clinical_summary']}")

            # Diversity
            click.echo(f"\nDiversity Metrics:")
            click.echo(
                f"  Shannon Index: {report_data['diversity']['shannon_index']:.2f}"
            )
            click.echo(f"  Richness: {report_data['diversity']['richness']} taxa")

            # Dysbiosis
            dysb = report_data["dysbiosis_assessment"]
            click.echo(f"\nDysbiosis Assessment:")
            click.echo(
                f"  Status: {'DYSBIOTIC' if dysb['is_dysbiotic'] else 'HEALTHY'}"
            )
            click.echo(f"  Score: {dysb['dysbiosis_score']:.2f}")
            click.echo(f"  Recommendation: {dysb['recommendation']}")

            # Pathogens
            if report_data["detected_pathogens"]:
                click.echo(f"\nDetected Pathogens:")
                for p in report_data["detected_pathogens"]:
                    click.echo(
                        f"  {p['organism']} ({p['risk_level']}): {p['abundance_percent']:.2f}%"
                    )
            else:
                click.echo(f"\nNo pathogenic organisms detected")

    except Exception as e:
        click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


if __name__ == "__main__":
    cli()
