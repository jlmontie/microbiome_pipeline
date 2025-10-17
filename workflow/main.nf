#!/usr/bin/env nextflow

/*
 * Microbiome Metagenomic Analysis Pipeline
 * 
 * QC -> Kraken2 Classification -> Bracken Profiling -> Abundance Tables
 * 
 * This pipeline processes paired-end sequencing data through quality control,
 * taxonomic classification, and abundance estimation.
 */

nextflow.enable.dsl = 2

// Pipeline version
params.version = "0.1.0"

// Input parameters
params.reads = null
params.kraken_db = null
params.outdir = "results"
params.help = false

// QC parameters
params.min_quality = 20
params.min_length = 50

// Kraken2 parameters
params.kraken_confidence = 0.0
params.kraken_threads = 4

// Bracken parameters
params.bracken_level = "S"  // Species level
params.bracken_threshold = 0

if (params.help) {
    println("""
    Microbiome Metagenomic Analysis Pipeline v${params.version}
    
    Usage:
        nextflow run main.nf --reads 'path/to/*_R{1,2}.fastq.gz' --kraken_db /path/to/db
    
    Required arguments:
        --reads                 Path to paired-end FASTQ files (glob pattern)
        --kraken_db             Path to Kraken2 database directory
    
    Optional arguments:
        --outdir                Output directory (default: results)
        --min_quality           Minimum quality score for filtering (default: 20)
        --min_length            Minimum read length after trimming (default: 50)
        --kraken_confidence     Kraken2 confidence threshold (default: 0.0)
        --kraken_threads        Number of threads for Kraken2 (default: 4)
        --bracken_level         Taxonomic level for Bracken (default: S for species)
        --help                  Show this help message
    """.stripIndent())
    exit(0)
}

// Validate inputs
if (!params.reads) {
    println("Error: --reads parameter is required")
    exit(1)
}

if (!params.kraken_db) {
    println("Error: --kraken_db parameter is required")
    exit(1)
}

log.info """
    ============================================================
    Microbiome Metagenomic Analysis Pipeline v${params.version}
    ============================================================
    Input reads:           ${params.reads}
    Kraken2 database:      ${params.kraken_db}
    Output directory:      ${params.outdir}
    Min quality:           ${params.min_quality}
    Min read length:       ${params.min_length}
    Kraken2 confidence:    ${params.kraken_confidence}
    Kraken2 threads:       ${params.kraken_threads}
    Bracken level:         ${params.bracken_level}
    ============================================================
""".stripIndent()

// Input channel
Channel
    .fromFilePairs(params.reads, checkIfExists: true)
    .set { read_pairs }

// Process 1: FastQC Quality Control
process FASTQC {
    tag "${pair_id}"
    publishDir "${params.outdir}/fastqc", mode: 'copy'
    
    input:
    tuple val(pair_id), path(reads)
    
    output:
    tuple val(pair_id), path("*_fastqc.{zip,html}"), emit: qc_results
    
    script:
    """
    fastqc -q ${reads}
    """
}

// Process 2: Read filtering with fastp
process FASTP {
    tag "${pair_id}"
    publishDir "${params.outdir}/trimmed", mode: 'copy', pattern: "*.fastq.gz"
    
    input:
    tuple val(pair_id), path(reads)
    
    output:
    tuple val(pair_id), path("${pair_id}_R{1,2}_trimmed.fastq.gz"), emit: trimmed_reads
    path "${pair_id}.fastp.json", emit: qc_stats
    
    script:
    """
    fastp -i ${reads[0]} -I ${reads[1]} \
          -o ${pair_id}_R1_trimmed.fastq.gz -O ${pair_id}_R2_trimmed.fastq.gz \
          -q ${params.min_quality} -l ${params.min_length} \
          -j ${pair_id}.fastp.json
    """
}

// Process 3: Kraken2 Taxonomic Classification
process KRAKEN2 {
    tag "${pair_id}"
    publishDir "${params.outdir}/kraken2", mode: 'copy', pattern: "*.{txt,report}"
    
    input:
    tuple val(pair_id), path(reads)
    path kraken_db
    
    output:
    tuple val(pair_id), path("${pair_id}.kraken2.txt"), emit: kraken_output
    tuple val(pair_id), path("${pair_id}.kraken2.report"), emit: kraken_report
    
    script:
    """
    kraken2 --db ${kraken_db} \
            --paired ${reads[0]} ${reads[1]} \
            --confidence ${params.kraken_confidence} \
            --threads ${params.kraken_threads} \
            --report ${pair_id}.kraken2.report \
            > ${pair_id}.kraken2.txt
    """
}

// Process 4: Bracken Abundance Estimation
process BRACKEN {
    tag "${pair_id}"
    publishDir "${params.outdir}/bracken", mode: 'copy', pattern: "*.{txt,report}"
    
    input:
    tuple val(pair_id), path(kraken_report)
    path kraken_db
    
    output:
    tuple val(pair_id), path("${pair_id}.bracken.txt"), emit: bracken_output
    tuple val(pair_id), path("${pair_id}.bracken.report"), emit: bracken_report
    
    script:
    """
    bracken -d ${kraken_db} \
            -i ${kraken_report} \
            -o ${pair_id}.bracken.txt \
            -w ${pair_id}.bracken.report \
            -r 100 \
            -l ${params.bracken_level} \
            -t ${params.bracken_threshold}
    """
}

// Process 5: Generate Abundance Table
process ABUNDANCE_TABLE {
    tag "aggregating results"
    publishDir "${params.outdir}", mode: 'copy'
    
    input:
    path bracken_files
    
    output:
    path "abundance_table.tsv", emit: abundance_table
    path "abundance_table.json", emit: abundance_json
    
    script:
    """
    python3 << 'EOF'
    import pandas as pd
    import json
    from pathlib import Path
    
    bracken_files = list(Path('.').glob('*.bracken.txt'))
    
    # Read all bracken files
    all_data = {}
    for bf in sorted(bracken_files):
        sample_id = bf.stem.replace('.bracken', '')
        df = pd.read_csv(bf, sep='\\t')
        # Use taxonomy name as index and abundance as column
        all_data[sample_id] = pd.Series(
            df['new_est_reads'].values,
            index=df['name'].values
        )
    
    # Create combined table
    abundance_df = pd.DataFrame(all_data)
    abundance_df = abundance_df.fillna(0)
    
    # Normalize to relative abundance (0-1)
    abundance_df_normalized = abundance_df.div(abundance_df.sum(axis=0), axis=1)
    
    # Save as TSV
    abundance_df_normalized.to_csv('abundance_table.tsv', sep='\\t')
    
    # Save as JSON
    output_dict = abundance_df_normalized.to_dict(orient='index')
    with open('abundance_table.json', 'w') as f:
        json.dump(output_dict, f, indent=2)
    
    print(f"Generated abundance table with {len(abundance_df)} taxa and {len(abundance_df.columns)} samples")
    EOF
    """
}

// Process 6: Quality Summary Report
process QC_SUMMARY {
    publishDir "${params.outdir}", mode: 'copy'
    
    input:
    path fastqc_files
    path fastp_files
    
    output:
    path "qc_summary.txt"
    
    script:
    """
    python3 << 'EOF'
    import json
    from pathlib import Path
    
    # Parse FastP results
    print("Quality Control Summary Report")
    print("="*50)
    print()
    
    fastp_files = list(Path('.').glob('*.fastp.json'))
    
    total_reads_before = 0
    total_reads_after = 0
    
    for fp in sorted(fastp_files):
        with open(fp) as f:
            data = json.load(f)
        sample_id = fp.stem.replace('.fastp', '')
        reads_before = data['summary']['before_filtering']['total_reads']
        reads_after = data['summary']['after_filtering']['total_reads']
        total_reads_before += reads_before
        total_reads_after += reads_after
        
        pct_retained = (reads_after / reads_before * 100) if reads_before > 0 else 0
        print(f"{sample_id}:")
        print(f"  Reads before filtering: {reads_before:,}")
        print(f"  Reads after filtering: {reads_after:,}")
        print(f"  Retention rate: {pct_retained:.1f}%")
        print()
    
    overall_retention = (total_reads_after / total_reads_before * 100) if total_reads_before > 0 else 0
    print(f"Overall Statistics:")
    print(f"  Total reads (input): {total_reads_before:,}")
    print(f"  Total reads (after QC): {total_reads_after:,}")
    print(f"  Overall retention: {overall_retention:.1f}%")
    EOF
    """
}

// Workflow definition
workflow {
    // Quality control
    FASTQC(read_pairs)
    FASTP(read_pairs)
    
    // Taxonomic classification
    KRAKEN2(FASTP.out.trimmed_reads, params.kraken_db)
    
    // Abundance estimation
    BRACKEN(KRAKEN2.out.kraken_report, params.kraken_db)
    
    // Generate summary tables
    ABUNDANCE_TABLE(BRACKEN.out.bracken_output.collect())
    QC_SUMMARY(FASTQC.out.qc_results.collect(), FASTP.out.qc_stats.collect())
}

workflow.onComplete {
    log.info """
        ============================================================
        Pipeline completed successfully!
        Results saved to: ${params.outdir}
        ============================================================
    """.stripIndent()
}

workflow.onError {
    log.info """
        ============================================================
        Pipeline FAILED
        Error message: ${workflow.errorMessage}
        ============================================================
    """.stripIndent()
}
