#!/bin/bash
cd "$(dirname "$0")/.."
{
echo "=== SETUP START $(date -u) ==="
echo "PWD: $(pwd)"
echo "--- n8n check ---"
which n8n || echo "N8N_NOT_FOUND"
n8n --version 2>&1 | head -2 || true
echo "--- kill old n8n ---"
pkill -f "n8n start" 2>/dev/null || true
sleep 2
echo "--- import workflows ---"
for f in apify-n8n-outreach-workflows/workflows/shopify-revenue-leak-audit.json \
         apify-n8n-outreach-workflows/workflows/woocommerce-wp-plugin-audit.json \
         apify-n8n-outreach-workflows/templates/n8n-website-email-extractor.json \
         apify-n8n-outreach-workflows/workflows/b2b-dns-ats-intent-enrichment.json; do
  if [ -f "$f" ]; then
    echo "IMPORT: $f"
    n8n import:workflow --input="$f" 2>&1 || echo "IMPORT_FAILED: $f"
  else
    echo "MISSING: $f"
  fi
done
echo "--- start n8n ---"
nohup n8n start > /tmp/n8n.log 2>&1 &
sleep 20
echo "--- n8n log tail ---"
tail -30 /tmp/n8n.log 2>/dev/null || echo "NO_LOG"
echo "=== SETUP DONE $(date -u) ==="
} > SETUP-STATUS.txt 2>&1
