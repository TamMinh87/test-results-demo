#!/usr/bin/env bash
# Runs the Postman collection twice: the regular folders, then the data-driven folder once per CSV row.
# Writes JUnit XML to results/ and HTML reports to reports/newman/. Exits non-zero if any run failed.
set -uo pipefail
BASE_URL="${BASE_URL:-http://localhost:8000}"
mkdir -p results reports/newman
common=(postman/collection.json -e postman/environments/local.postman_environment.json
        --env-var "baseUrl=$BASE_URL" --reporters cli,junit,htmlextra --color on)

npx newman run "${common[@]}" \
  --folder Health --folder Users --folder Orders --folder Reports \
  --reporter-junit-export results/newman-api.xml \
  --reporter-htmlextra-export reports/newman/api.html
status=$?

npx newman run "${common[@]}" \
  --folder "Create user (data-driven)" -d postman/data/create-users.csv \
  --reporter-junit-export results/newman-create-users.xml \
  --reporter-htmlextra-export reports/newman/create-users.html
[ $? -ne 0 ] && status=1
exit $status
