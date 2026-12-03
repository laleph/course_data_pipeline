#!/bin/bash
# This script runs the entire (UG) pipeline to map HIS courses to KEU courses.
#   input:  test_SOAP_for_KEU_demo.xml   (HIS SOAP response, supplied by hand)
#   output: intermediate.json, UG_keu_courses.json, *schema.json
set -euo pipefail
cd "$(dirname "$0")"

# Fetch English courses from UG HIS via SOAP (UG only, requires network access to HISQIS).
# The PHP fetcher is not part of this repository.
# php src/english_courses.php

# Generate the JSON schema files
uv run src/KreativEU.py --output-dir .

# Convert HIS XML to intermediate JSON (xml tooling is worse than json tooling).
# This is an intermediate step. It is also used for minor data fixes and debugging purposes.
# Demo data: test_SOAP_for_KEU_demo.xml, see
# https://politecnicotomar.sharepoint.com/:f:/r/teams/WP2KreativEUAlliance/Documentos%20Partilhados/11_D2.1_Course_Catalogue/20250417_Prototype_Course_Catalogue?csf=1&web=1&e=0X6cCZ
uv run src/xml2json.py --xml-file test_SOAP_for_KEU_demo.xml --json-output intermediate.json

# Map the intermediate JSON to KEU courses
uv run src/HIS2KEU_mapping.py --json-input intermediate.json --json-output UG_keu_courses.json
