#!/usr/bin/env bash
# Uppstartsskriptet för molnmiljön där den kodande agenten och granskaren arbetar
# (planen 2026-12-04, del L steg L6 och L7).
#
# STATUS: skrivet, inte prövat i en riktig molnmiljö. Klistras in som miljöns
# uppstartsskript hos Claude Code i molnet.
#
# Miljön har INGA hemligheter: ingen .env.deploy, ingen Railway-nyckel, ingen databas.
# Nätåtkomsten begränsas i miljöns inställning till GitHub och paketregistren
# (registry.npmjs.org, pypi.org, files.pythonhosted.org, playwright.azureedge.net och
# Googles typsnitt för bildskriptet). Skriptet installerar beroenden, Playwright och
# typsnitten som bildskriptet kräver (Geist och Fraunces), och gör inget annat.
set -euo pipefail

cd "${CLAUDE_PROJECT_DIR:-$(pwd)}"

# Spärr: en hemlighet i miljön är ett fel i inställningen, inte något att använda.
for namn in DATABASE_URL RAILWAY_TOKEN RAILWAY_API_TOKEN SNAJP_MASTER_API_KEY ANTHROPIC_API_KEY ENV_DEPLOY; do
  if [ -n "${!namn:-}" ]; then
    echo "STOPP: miljön bär $namn. Molnmiljön ska sakna hemligheter." >&2
    exit 1
  fi
done
if [ -f .env.deploy ]; then
  echo "STOPP: .env.deploy finns i arbetskopian." >&2
  exit 1
fi

# Node-beroenden exakt enligt låsfilen, utan skript från paketen.
npm ci --ignore-scripts --no-audit --no-fund

# Python för backendens invarianter (bara läsande tester, ingen databas).
python3 -m pip install --quiet -r snajp-support/requirements.txt

# Playwright med Chromium för bildskriptet (scripts/shoot.mjs).
npx --no-install playwright install --with-deps chromium

# Typsnitten bildskriptet kräver. Bildskriptet avbryter utan dem.
mkdir -p "$HOME/.local/share/fonts"
for familj in Geist Fraunces; do
  if ! fc-list | grep -qi "$familj"; then
    url="https://fonts.google.com/download?family=${familj}"
    curl -fsSL "$url" -o "/tmp/${familj}.zip" && unzip -oq "/tmp/${familj}.zip" -d "$HOME/.local/share/fonts/${familj}" || {
      echo "VARNING: typsnittet $familj gick inte att hämta; bildskriptet avbryter då." >&2
    }
  fi
done
fc-cache -f >/dev/null 2>&1 || true

echo "Molnmiljön klar: beroenden, Playwright och typsnitt. Inga hemligheter."
