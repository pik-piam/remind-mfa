# Export the steel production projections of mrindustry before they were replaced by the
# remind-mfa export, as a snapshot to compare the MFA projections against
# (notebooks/compare_mrindustry_mfa.py).
#
# Usage:
#   Rscript scripts/export_mrindustry_legacy_steel.R <mrindustry checkout> [<output csv>]
#
# <mrindustry checkout> is a source checkout of mrindustry from before the steel projections were
# removed, e.g. `git -C <mrindustry repo> archive 6822fcdd | tar -x -C <dir>`. It is loaded with
# devtools::load_all(), the input data comes from the configured madrat source folder.
#
# Writes two long csv files (region, year, scenario/variable, value) in t/yr at country level:
#   - <output csv>, by default mrindustry_legacy_steel_projections.csv in the madrat output folder
#     (MADRAT_OUTPUTFOLDER, from the environment or the .env file of this repository): the
#     variables ue_steel_primary and ue_steel_secondary of calcSteel_Projections(), before the
#     post-processing of calcFeDemandIndustry().
#   - mrindustry_worldsteel_production_by_process.csv next to it: the worldsteel production by
#     process that mrindustry derives the historical primary and secondary production from.

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 1 || length(args) > 2) {
  stop("Usage: Rscript export_mrindustry_legacy_steel.R <mrindustry checkout> [<output csv>]")
}
mrindustry_path <- normalizePath(args[[1]], mustWork = TRUE)

#' Madrat output folder from the environment or the .env file of the repository.
madrat_output_folder <- function() {
  folder <- Sys.getenv("MADRAT_OUTPUTFOLDER")
  script_arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
  if (!nzchar(folder) && length(script_arg) == 1) {
    repo_root <- dirname(dirname(normalizePath(sub("^--file=", "", script_arg))))
    dotenv <- file.path(repo_root, ".env")
    if (file.exists(dotenv)) {
      line <- grep("^\\s*MADRAT_OUTPUTFOLDER\\s*=", readLines(dotenv), value = TRUE)
      if (length(line) > 0) {
        folder <- trimws(gsub("[\"']", "", sub("^[^=]*=", "", line[[1]])))
        if (!startsWith(folder, "/")) folder <- file.path(repo_root, folder)
      }
    }
  }
  if (!nzchar(folder)) {
    stop("Set MADRAT_OUTPUTFOLDER or pass the output path as second argument.")
  }
  folder
}

output_path <- if (length(args) == 2) {
  args[[2]]
} else {
  file.path(madrat_output_folder(), "mrindustry_legacy_steel_projections.csv")
}
worldsteel_path <- file.path(
  dirname(output_path), "mrindustry_worldsteel_production_by_process.csv"
)

devtools::load_all(mrindustry_path, export_all = FALSE, quiet = TRUE)
madrat::setConfig(packages = c(madrat::getConfig("packages"), "mrindustry"), .cfgchecks = FALSE)

# Gt/yr, iso3c x year x scenario.pf
projections <- madrat::calcOutput(
  "Steel_Projections",
  subtype = "production",
  scenarios = c("SSP1", "SSP2", "SSP3", "SSP4", "SSP5"),
  match.steel.historic.values = TRUE,
  match.steel.estimates = "IEA_ETP",
  aggregate = FALSE,
  supplementary = FALSE
)
projections <- magclass::as.data.frame(projections, rev = 3)
stopifnot(ncol(projections) == 5) # iso3c, year, scenario, pf, value
names(projections) <- c("region", "year", "scenario", "variable", "value")
projections$value <- projections$value * 1e9 # Gt/yr -> t/yr
dir.create(dirname(output_path), showWarnings = FALSE, recursive = TRUE)
utils::write.csv(projections, output_path, row.names = FALSE)
message("Wrote ", output_path)

# kt/yr, raw worldsteel data with iso3c codes, including former countries (e.g. YUG) and
# Belgium-Luxembourg (blx)
worldsteel <- quitte::madrat_mule(madrat::readSource("worldsteel", convert = FALSE))
process_names <- c(
  "Production in Oxygen-Blown Converters" = "BOF",
  "Production in Open Hearth Furnaces" = "OHF",
  "Production in Electric Arc Furnaces" = "EAF",
  "DRI Production" = "DRI",
  "Total Production of Crude Steel" = "Total"
)
worldsteel$name <- as.character(worldsteel$name) # a factor
worldsteel <- worldsteel[worldsteel$name %in% names(process_names), ]
worldsteel <- data.frame(
  region = worldsteel$iso3c,
  year = worldsteel$year,
  variable = unname(process_names[worldsteel$name]),
  value = worldsteel$value * 1e3 # kt/yr -> t/yr
)
utils::write.csv(worldsteel, worldsteel_path, row.names = FALSE)
message("Wrote ", worldsteel_path)
