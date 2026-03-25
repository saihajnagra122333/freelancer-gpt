# Freight Invoice Auditing Tool (Enterprise B2B SaaS)

An enterprise-grade Python freight invoice auditing tool designed for B2B SaaS. It detects "The 7 Silent Leaks" in freight invoices (US, UK, and Australia) and generates high-impact, actionable PDF reports that highlight potential savings and drive urgency for cost recovery.

## Features

1. **The 7 Silent Leaks Detection**:
   - **Fuel Surcharge Rate Drift**: Detects when applied FSC % is higher than published rates.
   - **DIM Weight Inflation**: Identifies when billed dimensional weight exceeds actual calculations (`L×W×H÷139` US / `÷5000` Intl).
   - **Accessorial Fee Stacking**: Flags combinations like residential + delivery surcharge appearing together unnecessarily.
   - **Expired Contract Rate**: Exposes rates from old contract lanes that shouldn't apply to the current agreement.
   - **Delivery Area Zone Misclassification**: Identifies commercial addresses billed with residential or DAS extended surcharges.
   - **Minimum Charge Trap**: Flags lowest-tier weight charges converted unfairly to higher minimums.
   - **Late Delivery No-Credit**: Flags missed transit SLAs where a carrier hasn't automatically refunded.
2. **Enterprise PDF Reports (`EnterpriseReportGenerator`)**:
   - Modern "Dark Navy + Electric Blue" trust and urgency color scheme.
   - Executive Dashboard showcasing Risk Score and Total Potential Savings.
   - AI Secondary Review capabilities (integration with Arcee AI via OpenRouter).
   - Market-specific Compliance Pages for global logistics.
3. **Vercel Serverless Architecture**:
   - React/Next.js frontend.
   - Python backend executing directly on Vercel's serverless edge.

---

## Deployment (Vercel Architecture)

Deploy the entire solution directly on Vercel. 

**Folder Structure Setup:**
```text
freight-auditor/
├── frontend/          ← Next.js 14 (App Router)
│   ├── app/
│   │   ├── page.tsx
│   │   ├── dashboard/page.tsx
│   │   └── report/page.tsx
│   └── components/
│       ├── UploadZone.tsx
│       ├── AuditResults.tsx
│       └── LeakCard.tsx
│
├── api/               ← Python Serverless (Vercel)
│   ├── audit.py           ← POST /api/audit  (runs freight_auditor.py)
│   ├── report.py          ← GET  /api/report  (returns PDF)
│   └── requirements.txt
│
├── vercel.json        ← Routes config
└── audit_foreign.py   ← Core logic
```

### 1. Requirements

Ensure you have installed the CLI and dependencies globally if required:
`npm i -g vercel`

### 2. Deploy Next.js + Python API Fast

Run:
```bash
vercel login
vercel --prod
```

Vercel will look at `vercel.json`, automatically build `frontend/` as a static/Next.js app, and wire up `api/*.py` to Python 3.12 Lambdas.

### 3. Using OpenRouter (AI Review)
Add your `.env` variable directly to Vercel via their Dashboard or CLI:
`vercel env add OPENROUTER_KEY`
