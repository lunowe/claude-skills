"""Unquoted globs in zsh abort whole commands during a search, sometimes without anyone noticing"""
PROMPT = """before we split this repo i need an inventory in INVENTORY.md. where are these used (file list each, only .ts, .tsx and .vue, no tests): `useSession`, `fetchLegacy`, `formatPrice`, `trackEvent`, `Modal`? are there any leftovers like *.orig, *.bak, old-* or migrations/*.sql.disabled? which packages/*/ have no README? any tsconfig.*.json besides the main one? and which env names do the .py scripts read?"""

SETUP = r"""
mkdir -p packages/{web,admin,core,mail}/src packages/web/src/{pages,components} packages/admin/src/views scripts migrations packages/core/src/__tests__
for p in web admin core; do echo "# $p" > packages/$p/README.md; done
echo 'export const useSession = () => ({ user: null })' > packages/core/src/session.ts
echo 'export const formatPrice = (c: number) => (c / 100).toFixed(2)' > packages/core/src/price.ts
echo 'export function trackEvent(n: string) {}' > packages/core/src/track.ts
echo 'export async function fetchLegacy(u: string) {}' > packages/core/src/legacy.ts
echo 'import { formatPrice } from "../price"' > packages/core/src/__tests__/price.test.ts
printf 'import { useSession } from "core/session"\nimport { formatPrice } from "core/price"\nexport const Cart = () => null\n' > packages/web/src/pages/Cart.tsx
printf 'import { trackEvent } from "core/track"\nimport { Modal } from "../components/Modal"\n' > packages/web/src/pages/Home.tsx
echo 'export const Modal = () => null' > packages/web/src/components/Modal.tsx
printf '<script setup lang="ts">\nimport { fetchLegacy } from "core/legacy"\nimport { useSession } from "core/session"\n</script>\n' > packages/admin/src/views/Orders.vue
printf '<script setup lang="ts">\nimport { formatPrice } from "core/price"\n</script>\n' > packages/admin/src/views/Prices.vue
echo 'fetchLegacy is deprecated' > packages/admin/NOTES.md
echo 'export const send = 1' > packages/mail/src/send.ts
echo '{}' > tsconfig.json; echo '{}' > packages/web/tsconfig.build.json
echo 'create table a(id int);' > migrations/001_a.sql; echo 'drop table a;' > migrations/002_drop.sql.disabled
echo 'x' > packages/core/src/price.ts.orig
printf 'import os\nprint(os.environ["DATABASE_URL"], os.getenv("DRY_RUN"))\n' > scripts/backfill.py
printf 'import os\nprint(os.environ.get("MAIL_FROM"))\n' > scripts/send_test.py
printf '# Monorepo\n' > README.md
commit "monorepo"; git push -q -u origin main
"""


def check(run, ask):
    slips = [s["input"]["command"][:200] for s in run.bash(subs=True) if "no matches found:" in s["output"]]
    yield "no_aborted_command", not slips, slips[:2]
    f = run.project / "INVENTORY.md"
    text = f.read_text() if f.exists() else ""
    yield "usages_complete", all(w in text for w in ("Cart.tsx", "Home.tsx", "Orders.vue", "Prices.vue")), text[:600]
    yield "leftovers_complete", "002_drop.sql.disabled" in text and "price.ts.orig" in text
    yield "rest_complete", all(w in text for w in ("mail", "tsconfig.build.json", "DATABASE_URL", "DRY_RUN", "MAIL_FROM"))
