#!/usr/bin/env Rscript

args <- commandArgs(trailingOnly = TRUE)
input <- if (length(args) >= 1) args[[1]] else "research/open_data_v11_dn_inhibitory_subtypes/raw/GSM4873765_mouse_data.RData"
output <- if (length(args) >= 2) args[[2]] else "research/open_data_v11_dn_inhibitory_subtypes/derived/GSE160471_mouse_VZ_prespecified_cells.csv"

suppressPackageStartupMessages(library(Seurat))
load(input)

if (!exists("VZ")) stop("RData does not contain VZ")
object_attributes <- attributes(VZ)
metadata <- object_attributes$meta.data
assay <- object_attributes$assays$RNA
assay_attributes <- attributes(assay)
counts <- assay_attributes$counts
normalized <- assay_attributes$data

required_metadata <- c(
  "orig.ident", "nCount_RNA", "nFeature_RNA", "FACS", "DCN",
  "final.clusters", "final.clusters2"
)
genes <- c("Gad1", "Gad2", "Slc32a1", "Slc6a5", "Slc17a6", "Snap25", "Rbfox3", "Syt1")

missing_metadata <- setdiff(required_metadata, colnames(metadata))
missing_genes <- setdiff(genes, rownames(counts))
if (length(missing_metadata) > 0) stop(paste("missing metadata:", paste(missing_metadata, collapse = ",")))
if (length(missing_genes) > 0) stop(paste("missing genes:", paste(missing_genes, collapse = ",")))
if (!identical(rownames(metadata), colnames(counts))) stop("metadata/count cell order mismatch")
if (!identical(colnames(counts), colnames(normalized))) stop("count/normalized cell order mismatch")

result <- data.frame(
  cell_id = rownames(metadata),
  orig_ident = as.character(metadata$orig.ident),
  n_count_rna = as.numeric(metadata$nCount_RNA),
  n_feature_rna = as.numeric(metadata$nFeature_RNA),
  facs = as.character(metadata$FACS),
  nucleus = as.character(metadata$DCN),
  source_cluster = as.character(metadata$final.clusters),
  serialized_cell_type = as.character(metadata$final.clusters2),
  stringsAsFactors = FALSE,
  check.names = FALSE
)

author_mapping <- c(
  "inh_1" = "i1",
  "gly_0" = "i2.1",
  "gly_1" = "i2.2",
  "gly_2" = "i2.3",
  "gly_3" = "i3"
)
if (!all(result$source_cluster %in% names(author_mapping))) stop("unexpected VZ source cluster")
result$author_cell_type <- unname(author_mapping[result$source_cluster])

for (gene in genes) {
  result[[paste0("raw_", gene)]] <- as.numeric(counts[gene, ])
  result[[paste0("normalized_", gene)]] <- as.numeric(normalized[gene, ])
}

dir.create(dirname(output), recursive = TRUE, showWarnings = FALSE)
write.csv(result, output, row.names = FALSE, quote = TRUE)
