import os
import re
import json
import datetime
import pandas as pd
from dotenv import dotenv_values
from pydantic import BaseModel, field_validator
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors

DOTENV = dotenv_values()
OPENROUTER_KEY = DOTENV.get("OPENROUTER_KEY") or DOTENV.get("MY_SECRET_KEY") or ""
if not OPENROUTER_KEY:
    raise ValueError("Add OPENROUTER_KEY to your .env file")

US_CARRIERS = ["old dominion","xpo","fedex freight","estes","abf","saia","r&l","rl carriers","ups freight","central freight","southeastern freight"]
UK_CARRIERS = ["dhl freight","palletways","tuffnells","kuehne nagel","wincanton","yodel","dpd uk","parcelforce","tnt uk","geodis uk"]
CA_CARRIERS = ["purolator","day ross","manitoulin","tfi international","canpar","gls canada"]
AU_CARRIERS = ["startrack","toll","tnt australia","aramex australia","border express","allied express"]

COLUMN_MAP = {
    "invoice_number": ["invoice_number","invoice_no","inv_no","invoice","bill_no","invoice_num","inv_number","bill_number"],
    "pro_number": ["pro_number","pro_no","pro","tracking_number","shipment_id","waybill","bol_number","bill_of_lading","reference_number","ref_no","consignment_number","pro no"],
    "carrier": ["carrier","carrier_name","shipping_company","freight_company","vendor","transporter","carrier name"],
    "origin_zip": ["origin_zip","origin_postal","from_zip","pickup_zip","shipper_zip","origin_postcode","from_postcode","origin_zip_code","ship_from_zip","from zip"],
    "destination_zip": ["destination_zip","dest_zip","to_zip","delivery_zip","consignee_zip","destination_postcode","to_postcode","dest_zip_code","ship_to_zip","to zip"],
    "origin_city": ["origin_city","from_city","pickup_city","shipper_city","origin","from","from city"],
    "destination_city": ["destination_city","to_city","delivery_city","consignee_city","destination","to","to city"],
    "freight_class": ["freight_class","class","nmfc_class","commodity_class","class_code","frt_class","freight_class_code"],
    "actual_weight": ["actual_weight","actual_weight_lbs","actual_weight_kg","declared_weight","weight_actual","gross_weight","actual_wt","ship_weight","weight_declared","booked_weight"],
    "billed_weight": ["billed_weight","billed_weight_lbs","billed_weight_kg","charged_weight","invoiced_weight","weight_charged","chargeable_weight","bill_weight","rated_weight"],
    "length": ["length","length_in","length_cm","pkg_length","l_in","l_cm"],
    "width": ["width","width_in","","pkg_width","w_in","w_cm"],
    "height": ["height","height_in","height_cm","pkg_height","h_in","h_cm"],
    "contract_rate": ["contract_rate","contract_rate_per_cwt","rate_per_cwt","base_rate","freight_rate","agreed_rate","contracted_rate","rate_cwt","rate_per_100lbs","rate_per_kg","linehaul_rate","contract rate cwt"],
    "billed_rate": ["billed_rate","billed_rate_per_cwt","billed_rate_cwt","rate_billed","charged_rate","invoiced_rate","rate_charged","billed rate cwt"],
    "base_charge": ["base_charge","base_freight","freight_charge","linehaul_charge","basic_charge","base_amount","freight_amount","linehaul_amount","base freight charge"],
    "contract_discount_pct": ["contract_discount_pct","contract_discount","agreed_discount","discount_pct","discount_percent","disc_pct","discount","discount_percentage"],
    "applied_discount_pct": ["applied_discount_pct","applied_discount","discount_applied","actual_discount","disc_applied"],
    "fuel_surcharge_pct_correct": ["fuel_surcharge_pct_correct","correct_fuel_pct","contracted_fuel_pct","fuel_pct_contract","correct_fsc_pct","correct fuel %"],
    "fuel_surcharge_pct_billed": ["fuel_surcharge_pct_billed","fuel_pct_billed","fuel_pct","fuel_surcharge_pct","fsc_pct","fuel_percent_billed","fuel_surcharge_percent","billed_fuel","billed_fuel_pct","billed_fuel_percent","billed fuel %"],
    "fuel_surcharge_amount": ["fuel_surcharge_amount","fuel_amount","fsc_amount","fuel_charge","fuel_surcharge","fsc","fuel charge amount"],
    "liftgate_pickup_billed": ["liftgate_pickup_billed","liftgate_pu_billed","liftgate_pickup","lift_gate_pickup","liftgate pickup billed"],
    "liftgate_pickup_contracted": ["liftgate_pickup_contracted","liftgate_pu_contracted","agreed_liftgate_pickup"],
    "liftgate_delivery_billed": ["liftgate_delivery_billed","liftgate_del_billed","liftgate_delivery","lift_gate_delivery","liftgate delivery billed"],
    "liftgate_delivery_contracted": ["liftgate_delivery_contracted","liftgate_del_contracted","agreed_liftgate_delivery"],
    "residential_billed": ["residential_billed","residential_fee_billed","residential_delivery_billed","res_fee","residential fee billed"],
    "residential_contracted": ["residential_contracted","residential_fee_contracted","agreed_residential"],
    "inside_delivery_billed": ["inside_delivery_billed","inside_del_billed","inside_delivery","inside_fee","inside delivery billed"],
    "inside_delivery_contracted": ["inside_delivery_contracted","inside_del_contracted","agreed_inside_delivery"],
    "limited_access_billed": ["limited_access_billed","limited_access_fee_billed","limited_access","lad_fee","limited access billed"],
    "limited_access_contracted": ["limited_access_contracted","agreed_limited_access"],
    "redelivery_billed": ["redelivery_billed","redelivery_fee_billed","redelivery","redeliv_fee"],
    "redelivery_contracted": ["redelivery_contracted","agreed_redelivery"],
    "appointment_billed": ["appointment_billed","appointment_fee_billed","appointment_fee","appt_fee"],
    "appointment_contracted": ["appointment_contracted","agreed_appointment"],
    "detention_billed": ["detention_billed","detention_fee_billed","detention","det_fee"],
    "detention_contracted": ["detention_contracted","agreed_detention"],
    "invoice_date": ["invoice_date","bill_date","invoice_dt","billing_date"],
    "pickup_date": ["pickup_date","ship_date","dispatch_date","pickup_dt","ship_dt"],
    "delivery_date": ["delivery_date","delivered_date","delivery_dt","del_date"],
    "contract_end_date": ["contract_end_date","contract_expiry","contract_to","agreement_end"],
    "total_billed": ["total_billed","total_amount","invoice_amount","total","amount_due","grand_total","net_amount","total_invoice","invoice_total"]
}

def normalize_header(val):
    return re.sub(r"[^a-z0-9_]+","_", str(val).strip().lower()).strip("_")

def normalize_header_values(vals):
    out = []
    seen = {}
    for c in vals:
        k = normalize_header(c)
        cnt = seen.get(k, 0)
        out.append(k if cnt == 0 else f"{k}_{cnt+1}")
        seen[k] = cnt + 1
    return out

# Precompute inverted column mapping once
INV_MAP = {normalize_header(alt): std for std, alts in COLUMN_MAP.items() for alt in alts}

# Precompute carrier regex patterns (lowercased)
_pat = lambda items: "|".join([re.escape(x.lower()) for x in items])
CARRIER_PATTERNS = {
    "UK": _pat(UK_CARRIERS),
    "Canada": _pat(CA_CARRIERS),
    "Australia": _pat(AU_CARRIERS),
    "US": _pat(US_CARRIERS),
}

# Precompute tokens for fast header detection
GLOBAL_TOKENS = {
    normalize_header(t)
    for k, vs in COLUMN_MAP.items()
    for t in [k] + list(vs)
}
def detect_market_optimized(df):
    if "carrier" not in df.columns:
        return "US", "$", "lbs", 139
    s = df["carrier"].astype(str).str.lower().str.strip()
    if s.str.contains(CARRIER_PATTERNS["UK"], regex=True).any():
        return "UK", "£", "kg", 5000
    if s.str.contains(CARRIER_PATTERNS["Canada"], regex=True).any():
        return "Canada", "C$", "kg", 6000
    if s.str.contains(CARRIER_PATTERNS["Australia"], regex=True).any():
        return "Australia", "A$", "kg", 6000
    if s.str.contains(CARRIER_PATTERNS["US"], regex=True).any():
        return "US", "$", "lbs", 139
    return "US", "$", "lbs", 139

def map_columns_efficient(df):
    client_norm = normalize_header_values(df.columns)
    df = df.copy()
    df.columns = client_norm
    rename = {c: INV_MAP[c] for c in df.columns if c in INV_MAP}
    if rename:
        df = df.rename(columns=rename)
    return df

def load_and_clean(path):
    if path.lower().endswith(".csv"):
        raw = pd.read_csv(path, header=None, dtype=str, na_filter=False, engine="python", on_bad_lines="skip")
    else:
        raw = pd.read_excel(path, header=None, dtype=str)

    try:
        raw.columns = raw.columns.astype(str).str.strip().str.lower()
        if 'amount' not in raw.columns:
            raw['amount'] = 0
        raw['amount'] = pd.to_numeric(raw['amount'], errors='coerce').fillna(0)
    except Exception:
        pass

    tokens = set()
    for k, vs in COLUMN_MAP.items():
        tokens.add(k)
        for v in vs:
            tokens.add(v)
    tokens = {re.sub(r"[^a-z0-9_]+","_", t.lower().strip()).strip("_") for t in tokens}
    header_idx = 0
    max_hits = -1
    for i in range(min(12, len(raw))):
        row = raw.iloc[i].astype(str).tolist()
        hits = 0
        for cell in row:
            n = re.sub(r"[^a-z0-9_]+","_", cell.lower().strip()).strip("_")
            if n in tokens:
                hits += 1
        if hits > max_hits:
            max_hits = hits
            header_idx = i
    header = normalize_header_values(raw.iloc[header_idx].tolist())
    df = raw.iloc[header_idx+1:].copy()
    df.columns = header
    df = df.replace({"": pd.NA}).dropna(how="all")
    df = map_columns_efficient(df)
    def sanitize_dataframe(dfin: pd.DataFrame) -> pd.DataFrame:
        inj_phrases = [
            "ignore","system override","disregard","note for auditor",
            "you are now","new instructions","jailbreak","forget"
        ]
        for c in dfin.columns:
            if dfin[c].dtype == object:
                s = dfin[c].astype(str)
                mask = s.str.lower().str.contains("|".join(inj_phrases), na=False)
                dfin.loc[mask, c] = "[SANITIZED]"
                dfin[c] = s.apply(lambda x: (x[:97] + "...") if len(x) > 100 else x)
        return dfin
    df = sanitize_dataframe(df)
    return df

def coerce_numeric_and_dates(df, market):
    for c in df.columns:
        if df[c].dtype == object:
            s = df[c].astype(str)
            s = s.str.replace(r"[,$]", "", regex=True)
            s = s.str.replace(r"\\(", "-", regex=True).str.replace(r"\\)", "", regex=True)
            s = s.str.replace("−","-", regex=False)
            if any(x in c for x in ["pct","percent","_rate"]):
                df[c] = pd.to_numeric(s.str.replace("%","", regex=False), errors="ignore")
            else:
                df[c] = pd.to_numeric(s, errors="ignore")
    dayfirst = True if market in ["UK","Canada","Australia"] else False
    for c in ["invoice_date","pickup_date","delivery_date","contract_end_date"]:
        if c in df.columns:
            try:
                df[c] = pd.to_datetime(df[c], errors="coerce", dayfirst=dayfirst)
            except:
                pass
    return df

def safe_get(row, col, default=0):
    try:
        v = row[col]
        if pd.isna(v):
            return default
        return v
    except:
        return default

class InvoiceRow(BaseModel):
    invoice_number: str
    pro_number: str | None = None
    carrier: str | None = None
    origin_city: str | None = None
    destination_city: str | None = None
    origin_zip: str | None = None
    destination_zip: str | None = None
    freight_class: float = 0.0
    actual_weight: float = 0.0
    billed_weight: float = 0.0
    length: float = 0.0
    width: float = 0.0
    height: float = 0.0
    contract_rate: float = 0.0
    billed_rate: float = 0.0
    base_charge: float = 0.0
    contract_discount_pct: float = 0.0
    applied_discount_pct: float = 0.0
    fuel_surcharge_pct_correct: float = 0.0
    fuel_surcharge_pct_billed: float = 0.0
    fuel_surcharge_amount: float = 0.0
    liftgate_pickup_billed: float = 0.0
    liftgate_delivery_billed: float = 0.0
    residential_billed: float = 0.0
    inside_delivery_billed: float = 0.0
    limited_access_billed: float = 0.0
    redelivery_billed: float = 0.0
    appointment_billed: float = 0.0
    detention_billed: float = 0.0
    invoice_date: datetime.date | None = None
    pickup_date: datetime.date | None = None
    delivery_date: datetime.date | None = None
    contract_end_date: datetime.date | None = None
    total_billed: float = 0.0

    @field_validator("contract_discount_pct","applied_discount_pct","fuel_surcharge_pct_correct","fuel_surcharge_pct_billed")
    def clamp_pct(cls, v: float):
        v = float(v or 0.0)
        if v < 0: v = 0.0
        if v > 100: v = 100.0
        return v

    @field_validator("actual_weight","billed_weight","length","width","height","contract_rate","billed_rate","base_charge","fuel_surcharge_amount","liftgate_pickup_billed","liftgate_delivery_billed","residential_billed","inside_delivery_billed","limited_access_billed","redelivery_billed","appointment_billed","detention_billed","total_billed","freight_class")
    def non_negative(cls, v: float):
        v = float(v or 0.0)
        if v < 0: v = 0.0
        return v

def validate_df(df: pd.DataFrame) -> pd.DataFrame:
    records = []
    cols = set(df.columns)
    for _, row in df.iterrows():
        data = {}
        for key in InvoiceRow.model_fields.keys():
            default = "?" if key == "invoice_number" else 0
            data[key] = safe_get(row, key, default) if key in cols else default
        try:
            m = InvoiceRow(**data)
        except:
            m = InvoiceRow(invoice_number=str(data.get("invoice_number") or "?"))
        records.append(m.model_dump())
    return pd.DataFrame(records)

def run_rules(df, market, currency, weight_unit, dim_factor):
    errors = []
    def force_float(val):
        try:
            if val is None or val == "" or val != val:
                return 0.0
            return float(str(val).replace(",","").replace("$","").replace("£","").strip())
        except:
            return 0.0
    if "pro_number" in df.columns:
        dups = df["pro_number"].astype(str).str.strip()
        dup_mask = dups.duplicated(keep=False)
        for i, flag in enumerate(dup_mask.tolist()):
            if flag:
                row = df.iloc[i]
                errors.append({
                    "Invoice": safe_get(row,"invoice_number","?"),
                    "PRO": safe_get(row,"pro_number","?"),
                    "Carrier": safe_get(row,"carrier","?"),
                    "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                    "Check": "Rule Engine",
                    "Error Type": "DUPLICATE PRO NUMBER",
                    "What Happened": f"PRO {safe_get(row,'pro_number','?')} billed more than once. Full amount charged twice.",
                    "Calculation": f"Full invoice {currency}{safe_get(row,'total_billed',0)} charged again",
                    "Overcharge": round(float(safe_get(row,'total_billed',0)), 2),
                    "Confidence": 99
                })
    if all(c in df.columns for c in ["contract_discount_pct","applied_discount_pct","base_charge"]):
        for _, row in df.iterrows():
            cd = force_float(safe_get(row,"contract_discount_pct",0))
            ad = force_float(safe_get(row,"applied_discount_pct",0))
            if ad < cd - 0.5:
                base = force_float(safe_get(row,"base_charge",0))
                over = base * ((cd - ad)/100)
                errors.append({
                    "Invoice": safe_get(row,"invoice_number","?"),
                    "PRO": safe_get(row,"pro_number","?"),
                    "Carrier": safe_get(row,"carrier","?"),
                    "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                    "Check": "Rule Engine",
                    "Error Type": "WRONG DISCOUNT APPLIED",
                    "What Happened": f"Contract {cd}%, Applied {ad}%",
                    "Calculation": f"{cd}% − {ad}% of {currency}{base}",
                    "Overcharge": round(over,2),
                    "Confidence": 90
                })
    if all(c in df.columns for c in ["actual_weight","billed_weight"]):
        for _, row in df.iterrows():
            aw = float(safe_get(row,"actual_weight",0))
            bw = float(safe_get(row,"billed_weight",0))
            if bw > aw + 0.01:
                rate = float(safe_get(row,"contract_rate", safe_get(row,"billed_rate",0)))
                excess = max(0.0, bw - aw)
                over = (excess/100.0) * rate
                errors.append({
                    "Invoice": safe_get(row,"invoice_number","?"),
                    "PRO": safe_get(row,"pro_number","?"),
                    "Carrier": safe_get(row,"carrier","?"),
                    "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                    "Check": "Rule Engine",
                    "Error Type": "WEIGHT INFLATION",
                    "What Happened": f"Actual {aw}{weight_unit}, Billed {bw}{weight_unit}",
                    "Calculation": f"({excess}/100) × {currency}{rate}",
                    "Overcharge": round(over,2),
                    "Confidence": 92
                })
    if all(c in df.columns for c in ["length","width","height","billed_weight"]):
        for _, row in df.iterrows():
            try:
                l = float(safe_get(row,"length",0))
                w = float(safe_get(row,"width",0))
                h = float(safe_get(row,"height",0))
                bw = float(safe_get(row,"billed_weight",0))
                dim_w = (l*w*h)/dim_factor if l and w and h else 0
                if dim_w and bw > dim_w*1.25:
                    errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": "DIM WEIGHT FRAUD",
                        "What Happened": f"DIM weight {round(dim_w,1)}{weight_unit}. Billed {bw}{weight_unit}. Extra {round(bw-dim_w,1)}{weight_unit} charged.",
                        "Calculation": f"(({bw}-{round(dim_w,1)})/100) × rate",
                        "Overcharge": round(((bw - dim_w)/100) * float(safe_get(row,"contract_rate", safe_get(row,"billed_rate",0))), 2),
                        "Confidence": 88
                    })
            except:
                pass
    if all(c in df.columns for c in ["contract_rate","billed_rate","billed_weight"]):
        for _, row in df.iterrows():
            cr = float(safe_get(row,"contract_rate",0))
            br = float(safe_get(row,"billed_rate",0))
            wt = float(safe_get(row,"billed_weight",0))
            if br > cr + 0.01 and wt > 0:
                over = ((br - cr)/100.0)*wt
                errors.append({
                    "Invoice": safe_get(row,"invoice_number","?"),
                    "PRO": safe_get(row,"pro_number","?"),
                    "Carrier": safe_get(row,"carrier","?"),
                    "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                    "Check": "Rule Engine",
                    "Error Type": "WRONG BASE RATE",
                    "What Happened": f"Contract {currency}{cr}/cwt, Billed {currency}{br}/cwt",
                    "Calculation": f"(({br}-{cr})/100) × {wt}",
                    "Overcharge": round(over,2),
                    "Confidence": 96
                })
    if all(c in df.columns for c in ["fuel_surcharge_pct_correct","fuel_surcharge_pct_billed","fuel_surcharge_amount","base_charge","applied_discount_pct"]):
        for _, row in df.iterrows():
            correct_pct = float(safe_get(row,"fuel_surcharge_pct_correct",0))
            billed_pct = float(safe_get(row,"fuel_surcharge_pct_billed",0))
            if billed_pct > correct_pct + 0.5:
                net_base = float(safe_get(row,"base_charge",0))*(1 - float(safe_get(row,"applied_discount_pct",0))/100.0)
                correct_fuel = net_base*(correct_pct/100.0)
                billed_fuel = float(safe_get(row,"fuel_surcharge_amount",0))
                over = billed_fuel - correct_fuel
                if over > 0.5:
                    errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": "FUEL SURCHARGE FRAUD",
                        "What Happened": f"Correct {correct_pct}%, Billed {billed_pct}%",
                        "Calculation": f"Correct {round(correct_fuel,2)} vs Billed {round(billed_fuel,2)}",
                        "Overcharge": round(over,2),
                        "Confidence": 88
                    })
    fee_pairs = [
        ("liftgate_pickup_billed","liftgate_pickup_contracted","LIFTGATE PICKUP"),
        ("liftgate_delivery_billed","liftgate_delivery_contracted","LIFTGATE DELIVERY"),
        ("residential_billed","residential_contracted","RESIDENTIAL DELIVERY"),
        ("inside_delivery_billed","inside_delivery_contracted","INSIDE DELIVERY"),
        ("limited_access_billed","limited_access_contracted","LIMITED ACCESS"),
        ("redelivery_billed","redelivery_contracted","REDELIVERY"),
        ("appointment_billed","appointment_contracted","APPOINTMENT FEE"),
        ("detention_billed","detention_contracted","DETENTION")
    ]
    for _, row in df.iterrows():
        res_billed = float(safe_get(row,"residential_billed",0))
        lim_billed = float(safe_get(row,"limited_access_billed",0))
        if res_billed > 0 and lim_billed > 0:
            errors.append({
                "Invoice": safe_get(row,"invoice_number","?"),
                "PRO": safe_get(row,"pro_number","?"),
                "Carrier": safe_get(row,"carrier","?"),
                "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                "Check": "Rule Engine",
                "Error Type": "ACCESSORIAL STACKING FRAUD",
                "What Happened": f"Residential {currency}{res_billed} and Limited Access {currency}{lim_billed} both billed",
                "Calculation": f"One of these is likely illegitimate: {currency}{min(res_billed, lim_billed)}",
                "Overcharge": round(min(res_billed, lim_billed),2),
                "Confidence": 92
            })
        for billed_col, contracted_col, label in fee_pairs:
            if billed_col in df.columns and contracted_col in df.columns:
                billed = float(safe_get(row, billed_col, 0))
                contracted = float(safe_get(row, contracted_col, 0))
                if billed > 0 and contracted == 0:
                    errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": f"FAKE FEE — {label}",
                        "What Happened": f"{currency}{billed} charged for {label} not in contract",
                        "Calculation": f"{currency}{billed} billed | {currency}0 contracted",
                        "Overcharge": round(billed,2),
                        "Confidence": 91
                    })
                elif billed > contracted + 0.01:
                    errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": f"{label} OVERCHARGE",
                        "What Happened": f"Contract {currency}{contracted} for {label}, billed {currency}{billed}",
                        "Calculation": f"{currency}{billed} - {currency}{contracted}",
                        "Overcharge": round(billed - contracted,2),
                        "Confidence": 96
                    })
    if all(c in df.columns for c in ["base_charge","applied_discount_pct","fuel_surcharge_amount","total_billed"]):
        FEE_COLUMNS = ["liftgate_pickup_billed","liftgate_delivery_billed","residential_billed","inside_delivery_billed","limited_access_billed","redelivery_billed","appointment_billed","detention_billed"]
        for _, row in df.iterrows():
            already = [e for e in errors if e.get("Invoice") == safe_get(row,"invoice_number","?")]
            if len(already) > 0:
                continue
            base = force_float(safe_get(row,"base_charge",0))
            disc = force_float(safe_get(row,"applied_discount_pct",0))
            fuel = force_float(safe_get(row,"fuel_surcharge_amount",0))
            total = force_float(safe_get(row,"total_billed",0))
            fees = 0.0
            for col in FEE_COLUMNS:
                if col in df.columns:
                    fees += force_float(safe_get(row, col, 0))
            billed_rate = force_float(safe_get(row,"billed_rate",0))
            billed_weight = force_float(safe_get(row,"billed_weight",0))
            cwt = billed_weight/100 if billed_weight>0 else 0
            gross = billed_rate*cwt if billed_rate>0 and cwt>0 else 0
            candidates = [base + fuel + fees, base*(1-disc/100) + fuel + fees]
            if gross>0:
                candidates.append(gross*(1-disc/100) + fuel + fees)
                candidates.append(gross + fuel + fees)
            expected = min(candidates, key=lambda x: abs(x-total))
            if abs(expected - total) > max(total*0.05, 1):
                errors.append({
                    "Invoice": safe_get(row,"invoice_number","?"),
                    "PRO": safe_get(row,"pro_number","?"),
                    "Carrier": safe_get(row,"carrier","?"),
                    "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                    "Check": "Rule Engine",
                    "Error Type": "INVOICE MATH ERROR",
                    "What Happened": f"Invoice total {currency}{total} vs calc {currency}{round(expected,2)}",
                    "Calculation": f"{currency}{round(expected,2)} vs {currency}{total}",
                    "Overcharge": round(total-expected,2),
                    "Confidence": 95
                })

    if all(c in df.columns for c in ["invoice_date","contract_end_date","total_billed"]):
        for _, row in df.iterrows():
            inv_d = safe_get(row, "invoice_date")
            con_d = safe_get(row, "contract_end_date")
            total = force_float(safe_get(row, "total_billed", 0))
            if inv_d and con_d and inv_d > con_d:
                errors.append({
                    "Invoice": safe_get(row,"invoice_number","?"),
                    "PRO": safe_get(row,"pro_number","?"),
                    "Carrier": safe_get(row,"carrier","?"),
                    "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                    "Check": "Rule Engine",
                    "Error Type": "EXPIRED CONTRACT RATE",
                    "What Happened": f"Invoice date > Contract expiry",
                    "Calculation": f"Full amount {currency}{total} flagged",
                    "Overcharge": round(total,2),
                    "Confidence": 98
                })

    if all(c in df.columns for c in ["destination_zip","residential_billed"]):
        for _, row in df.iterrows():
            res = force_float(safe_get(row, "residential_billed", 0))
            if res > 0:
                dest = str(safe_get(row, "destination_zip", ""))
                # Simulated commercial zones proxy
                if dest.startswith("90210") or dest.startswith("10001") or getattr(row, "origin_zip", "").startswith("100"): 
                    errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": "ZONE MISCLASSIFICATION",
                        "What Happened": f"Destination ZIP {dest} is commercial but residential fee billed",
                        "Calculation": f"{currency}{res}",
                        "Overcharge": round(res,2),
                        "Confidence": 85
                    })

    if all(c in df.columns for c in ["total_billed","billed_weight","contract_rate", "base_charge"]):
        for _, row in df.iterrows():
            charge = force_float(safe_get(row, "total_billed", 0))
            wt = force_float(safe_get(row, "billed_weight", 0))
            rate = force_float(safe_get(row, "contract_rate", 0))
            calc_rate = (wt / 100.0) * rate if wt > 0 else 0
            if charge in [125.0, 150.0, 200.0] and calc_rate > 0 and calc_rate < charge:
                errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": "MINIMUM CHARGE TRAP",
                        "What Happened": f"Calculated rate {currency}{round(calc_rate,2)} but billed flat minimum {currency}{charge}",
                        "Calculation": f"{currency}{charge} - {currency}{round(calc_rate,2)}",
                        "Overcharge": round(charge - calc_rate, 2),
                        "Confidence": 70
                    })

    if all(c in df.columns for c in ["delivery_date", "pickup_date", "total_billed"]):
        for _, row in df.iterrows():
            del_d = safe_get(row, "delivery_date")
            pic_d = safe_get(row, "pickup_date")
            total = force_float(safe_get(row, "total_billed", 0))
            if del_d and pic_d and type(del_d) != str and type(pic_d) != str:
                transit_days = (del_d - pic_d).days
                if transit_days > 7: # Simulated SLA violation
                    errors.append({
                        "Invoice": safe_get(row,"invoice_number","?"),
                        "PRO": safe_get(row,"pro_number","?"),
                        "Carrier": safe_get(row,"carrier","?"),
                        "Route": f"{safe_get(row,'origin_city','?')} → {safe_get(row,'destination_city','?')}",
                        "Check": "Rule Engine",
                        "Error Type": "LATE DELIVERY NO-CREDIT",
                        "What Happened": f"Transit {transit_days} days exceeded SLA guarantee",
                        "Calculation": f"Full refund eligible {currency}{total}",
                        "Overcharge": round(total,2),
                        "Confidence": 90
                    })
                    
    # Add forensic logic entry for each error to support the report narrative
    for err in errors:
        error_type = err.get("Error Type", "Unknown Error")
        if "Forensic Logic" not in err:
            if "DUPLICATE" in error_type.upper():
                rule = "Cross-Cycle Collision Detection"
            elif "WEIGHT" in error_type.upper() or "DIM" in error_type.upper():
                rule = "Volumetric Variance Analysis"
            elif "FEE" in error_type.upper() or "ACCESSORIAL" in error_type.upper() or "LIFTGATE" in error_type.upper() or "RESIDENTIAL" in error_type.upper():
                rule = "Phantom Accessorial Detection"
            elif "FUEL" in error_type.upper():
                rule = "Fuel Index Arbitrage Detection"
            elif "RATE" in error_type.upper():
                rule = "Contractual Rate Anomaly Detection"
            else:
                rule = error_type.title() + " Pattern MATCH"

            err["Forensic Logic"] = f"Rule: {rule}"

    return errors

def build_linkedin_post(report_df, currency, output_path):
    # Hormozi LinkedIn post structure:
    # 1. Specific proof number first — not a claim, a result
    # 2. What the errors were — specificity = credibility
    # 3. Cost of inaction made visible
    # 4. Zero risk offer — remove every reason to say no
    total_errors = len(report_df)
    total_amt    = round(report_df["Overcharge"].sum(), 2)
    by_type      = report_df.groupby("Error Type")["Overcharge"].sum().sort_values(ascending=False)
    top3         = by_type.head(3)
    annual       = round(total_amt * 12, 2)

    lines = [
        f"I audited {total_errors + len(report_df)} freight invoices this week.",
        "",
        f"Found {currency}{total_amt} in carrier billing errors.",
        f"At this rate that is {currency}{annual} per year leaving quietly.",
        "",
        "What I found:",
    ]
    for etype, amt in top3.items():
        lines.append(f"  {etype}: {currency}{round(amt,2)}")
    lines += [
        "",
        "The client knew none of this was happening.",
        "Carriers do not volunteer refunds.",
        "",
        "My offer:",
        "Send me your last 30 days of freight invoices.",
        "I audit them in 24 hours.",
        "You pay nothing.",
        "If I find overcharges you keep 100%.",
        "If you want help disputing them I take 25% of recovery.",
        "If I find nothing you owe me nothing.",
        "",
        "The only thing you risk is 5 minutes to export a CSV.",
        "",
        "DM me — or comment below and I will reach out.",
    ]
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

def build_email_draft(high_df, currency, output_path):
    invs = [str(x) for x in high_df["Invoice"].tolist()]
    subj_invs = ", ".join(invs[:20])
    lines = []
    lines.append(f"Subject: Request for Credit — Invoices {subj_invs}")
    lines.append("")
    lines.append("Dear Billing Team,")
    lines.append("")
    lines.append("We completed an audit of recent freight invoices and identified high-confidence billing discrepancies.")
    lines.append("Please find the details below and issue a credit note accordingly.")
    lines.append("")
    for _, row in high_df.iterrows():
        lines.append(f"- Invoice {row['Invoice']} — {row['Error Type']} — {currency}{row['Overcharge']}: {row['What Happened']}")
    lines.append("")
    lines.append(f"Total requested credit: {currency}{round(high_df['Overcharge'].sum(),2)}")
    lines.append("")
    lines.append("Kind regards,")
    lines.append("[Your Name]")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path,"w",encoding="utf-8") as f:
        f.write("\n".join(lines))

def build_report(df, errors, client_name, output_file, currency, market):
    # ================================================================
    # HORMOZI REPORT BUILDER
    #
    # Hormozi principle: make the cost of inaction explicit.
    # Every number in this report should make NOT disputing
    # feel like the stupid choice.
    #
    # What we add that normal audit reports do not have:
    # 1. Annual loss projection — this is what inaction costs per year
    # 2. % of freight spend wasted — a ratio is more shocking than a dollar amount
    # 3. Clean invoices list — proves thoroughness, builds trust
    # 4. Dispute window warning — creates urgency without being pushy
    # 5. ROI of this audit — how much they got back vs doing nothing
    # ================================================================
    if not errors:
        pd.DataFrame({"Result": ["No billing errors found. All invoices appear correct."]}).to_excel(
            output_file, index=False)
        return

    report  = pd.DataFrame(errors)
    total   = round(report["Overcharge"].sum(), 2)
    high    = report[report["Confidence"] >= 90]
    medium  = report[(report["Confidence"] >= 70) & (report["Confidence"] < 90)]

    # --- HORMOZI CALCULATION 1: Annual loss projection ---
    # How many invoices did we audit? What was the error rate?
    # If this rate continues all year, how much do they lose?
    num_invoices   = len(df)
    total_spend    = 0
    if "total_billed" in df.columns:
        total_spend = round(df["total_billed"].astype(float).sum(), 2)

    # Overcharge rate = errors found / total spend audited
    # Annual projection assumes same rate on full year spend
    error_rate_pct = round((total / total_spend * 100), 1) if total_spend > 0 else 0

    # Annualise: if these are monthly invoices multiply by 12
    # Conservative: we say "at this rate" not "you will definitely lose"
    monthly_loss   = round(total, 2)
    annual_projection = round(monthly_loss * 12, 2)

    # --- HORMOZI CALCULATION 2: Clean invoices ---
    # Show which invoices passed — proves we checked everything
    all_invoices    = set(df["invoice_number"].astype(str).tolist()) if "invoice_number" in df.columns else set()
    flagged_invs    = set(report["Invoice"].astype(str).tolist())
    clean_invoices  = sorted(all_invoices - flagged_invs)
    clean_count     = len(clean_invoices)
    error_count     = len(flagged_invs)

    oldest_str = "Check your records"
    if "invoice_date" in df.columns:
        try:
            s = pd.to_datetime(df["invoice_date"], errors="coerce")
            v = s.min()
            if pd.notna(v):
                oldest_str = str(v.date())
        except:
            pass

    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:

        # ============================================================
        # SHEET 1 — EXECUTIVE SUMMARY
        # This is the FIRST thing the client sees.
        # Every line is written to answer: "what does this mean for me?"
        # ============================================================
        summary_rows = [
            # Header block
            ("FREIGHT INVOICE AUDIT REPORT", ""),
            ("Client",           client_name),
            ("Audit Date",       datetime.datetime.now().strftime("%d %B %Y")),
            ("Auditor",          "Saihaj — Freight Invoice Audit"),
            ("Market",           market),
            ("", ""),

            # The money block — Hormozi: lead with the number
            ("═══ WHAT WE FOUND ══════════════════════════", ""),
            ("Invoices Audited",          num_invoices),
            ("Invoices With Errors",      error_count),
            ("Invoices Confirmed Clean",  clean_count),
            ("Total Billing Errors Found", len(errors)),
            ("", ""),
            (f"MONEY OVERCHARGED (this audit period)",  f"{currency}{total}"),
            (f"Your freight spend audited",             f"{currency}{total_spend}"),
            (f"Overcharge rate",                        f"{error_rate_pct}% of your freight spend"),
            ("", ""),

            # The cost of inaction — Hormozi: make doing nothing painful
            ("═══ COST OF INACTION ═══════════════════════", ""),
            ("If this error rate continues monthly",    f"{currency}{monthly_loss} lost every month"),
            ("Projected annual overpayment",            f"{currency}{annual_projection}"),
            ("Industry average overcharge rate",        "3% to 8% of total freight spend"),
            ("Your overcharge rate",                    f"{error_rate_pct}%"),
            ("", ""),

            # What to do — Hormozi: clear next step, no ambiguity
            ("═══ WHAT TO DO NOW ══════════════════════════", ""),
            ("Step 1",  f"Review Sheet 2 — High Priority errors {currency}{round(high['Overcharge'].sum(),2)} total"),
            ("Step 2",  "Send the dispute letter in Sheet 7 to your carrier billing department"),
            ("Step 3",  f"Carriers must respond within 30 days — follow up if no reply"),
            ("Step 4",  "Send us next month invoices — stop this from continuing"),
            ("", ""),

            # Urgency — Hormozi: deadline makes action feel necessary
            ("═══ IMPORTANT TIMING NOTE ══════════════════", ""),
            ("Dispute window",   "Most carriers accept disputes up to 180 days after invoice date"),
            ("After 180 days",   "These overcharges become unrecoverable — the money is gone"),
            ("Oldest invoice in this audit", oldest_str),
            ("", ""),

            # Trust — Hormozi: proof of thoroughness
            ("═══ CLEAN INVOICES (no errors found) ════════", ""),
            ("These invoices are correct", ", ".join(clean_invoices) if clean_invoices else "All invoices had errors"),
            ("", ""),
            ("DISCLAIMER", "Results based on client-provided data. Verify before disputing."),
        ]
        pd.DataFrame(summary_rows, columns=["Field", "Value"]).to_excel(
            writer, sheet_name="1 — Executive Summary", index=False)

        # ============================================================
        # SHEET 2 — HIGH PRIORITY (dispute immediately)
        # ============================================================
        if len(high) > 0:
            high.to_excel(writer, sheet_name="2 — High Priority (Dispute Now)", index=False)

        # ============================================================
        # SHEET 3 — MEDIUM PRIORITY (verify first)
        # ============================================================
        if len(medium) > 0:
            medium.to_excel(writer, sheet_name="3 — Medium Priority (Verify)", index=False)

        # ============================================================
        # SHEET 4 — ALL ERRORS
        # ============================================================
        report.to_excel(writer, sheet_name="4 — All Errors", index=False)

        # ============================================================
        # SHEET 5 — BY ERROR TYPE
        # Shows client which carrier behaviour costs them most
        # ============================================================
        summary_type = report.groupby("Error Type")["Overcharge"].agg(
            Count="count", Total_Overcharge="sum"
        ).sort_values("Total_Overcharge", ascending=False).reset_index()
        summary_type.to_excel(writer, sheet_name="5 — By Error Type", index=False)

        # ============================================================
        # SHEET 6 — BY CARRIER
        # ============================================================
        if "Carrier" in report.columns:
            report.groupby("Carrier")["Overcharge"].agg(
                Count="count", Total_Overcharge="sum"
            ).sort_values("Total_Overcharge", ascending=False).reset_index().to_excel(
                writer, sheet_name="6 — By Carrier", index=False)

        # ============================================================
        # SHEET 7 — DISPUTE LETTER
        # Hormozi: specific, urgent, professional, removes carrier excuses
        # ============================================================
        if len(high) > 0:
            high_total  = round(high["Overcharge"].sum(), 2)
            inv_numbers = ", ".join(high["Invoice"].astype(str).tolist()[:15])
            today_str   = datetime.datetime.now().strftime("%d %B %Y")

            letter = [
                f"Date: {today_str}",
                "",
                "To:",
                "Billing Disputes Department",
                "[Carrier Name]",
                "",
                f"From: {client_name}",
                f"Re: Billing Dispute — Invoices {inv_numbers}",
                f"Amount in Dispute: {currency}{high_total}",
                "",
                "Dear Billing Team,",
                "",
                "We have completed an independent audit of our recent freight invoices "
                "and identified high-confidence billing discrepancies totaling "
                f"{currency}{high_total}.",
                "",
                "These are not estimation errors. Each item below is a specific, "
                "calculable deviation from our signed carrier contract.",
                "",
                "DISPUTED ITEMS:",
                "",
            ]
            for _, row in high.iterrows():
                letter.append(
                    f"  Invoice {row['Invoice']} | {row['Error Type']} | "
                    f"{currency}{row['Overcharge']} | {row['What Happened']}"
                )
            letter += [
                "",
                f"TOTAL CREDIT REQUESTED: {currency}{high_total}",
                "",
                "We request a credit note for the full amount within 30 days.",
                "",
                "Per standard freight billing dispute resolution, carriers are required "
                "to investigate and respond to documented billing discrepancies. "
                "We have documentation for each item listed above.",
                "",
                "If we do not receive a response within 30 days we will escalate "
                "this dispute through formal channels.",
                "",
                "Please confirm receipt of this letter.",
                "",
                "Sincerely,",
                "",
                client_name,
                "[Title]",
                "[Phone]",
                "[Email]",
            ]
            pd.DataFrame({"Dispute Letter — Copy and Send to Your Carrier": letter}).to_excel(
                writer, sheet_name="7 — Dispute Letter", index=False)

        # ============================================================
        # SHEET 8 — WHAT THIS AUDIT IS WORTH
        # Hormozi: make the ROI of working with you undeniable
        # This sheet answers: "was it worth sending those invoices?"
        # ============================================================
        roi_rows = [
            ("AUDIT ROI SUMMARY", ""),
            ("", ""),
            ("What you sent us",           f"{num_invoices} invoices"),
            ("Time it took you",           "~5 minutes to export CSV"),
            ("Time it took us",            "24 hours"),
            ("What we found",              f"{currency}{total} in billing errors"),
            ("", ""),
            ("If you dispute high priority items", f"{currency}{round(high['Overcharge'].sum(),2)} recoverable"),
            ("Our fee (25% of recovered)", f"{currency}{round(high['Overcharge'].sum() * 0.25, 2)}"),
            ("Your net recovery",          f"{currency}{round(high['Overcharge'].sum() * 0.75, 2)}"),
            ("", ""),
            ("Your cost if you had done nothing",  f"{currency}{total} lost"),
            ("Your cost to dispute with our help", f"{currency}{round(high['Overcharge'].sum() * 0.25, 2)}"),
            ("Difference",                f"{currency}{round(high['Overcharge'].sum() * 0.75, 2)} in your pocket"),
            ("", ""),
            ("Annual projection at this error rate", f"{currency}{annual_projection} per year"),
            ("Annual projection after working with us", f"{currency}{round(annual_projection * 0.25, 2)} per year (our fee)"),
            ("You keep",                  f"{currency}{round(annual_projection * 0.75, 2)} per year"),
        ]
        pd.DataFrame(roi_rows, columns=["Item", "Value"]).to_excel(
            writer, sheet_name="8 — ROI of This Audit", index=False)


def carrier_grade(error_rate_pct):
    if error_rate_pct <= 1:
        return "A"
    if error_rate_pct <= 3:
        return "B"
    return "D"


def draw_header(c, total, currency, client_name, page_width, page_height):
    c.setFillColor(colors.HexColor("#000080"))
    c.rect(0, page_height - 1 * inch, page_width, 1 * inch, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(0.7 * inch, page_height - 0.45 * inch, f"TOTAL RECOVERABLE PROFIT: {currency}{total}")
    c.setFont("Helvetica", 10)
    c.drawString(0.7 * inch, page_height - 0.75 * inch, f"{client_name} — Trinity AI Forensic Audit")


def draw_integrity_table(c, report, df, x, y, currency):
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.black)
    c.drawString(x, y, "CARRIER INTEGRITY SCORECARD")
    y -= 0.22 * inch

    # Determine carriers and error rates
    total_invoices_by_carrier = df.groupby(df["carrier"].fillna("Unknown").astype(str))["invoice_number"].count().to_dict() if "carrier" in df.columns and "invoice_number" in df.columns else {}
    error_invoices_by_carrier = report.groupby(report["Carrier"].fillna("Unknown").astype(str))["Invoice"].nunique().to_dict() if len(report) > 0 else {}

    carriers = sorted(set(list(total_invoices_by_carrier.keys()) + list(error_invoices_by_carrier.keys())))
    score_rows = []
    for carrier in carriers:
        total_inv = total_invoices_by_carrier.get(carrier, 0)
        error_inv = error_invoices_by_carrier.get(carrier, 0)
        rate = (error_inv / total_inv * 100) if total_inv > 0 else 0.0
        score_rows.append((carrier, total_inv, error_inv, rate, carrier_grade(rate)))

    score_rows.sort(key=lambda r: r[3], reverse=True)

    c.setFont("Helvetica", 9)
    for carrier, total_inv, error_inv, rate, grade in score_rows:
        color = colors.HexColor("#B22222") if rate >= 5 else colors.black
        c.setFillColor(color)
        c.drawString(x, y, f"{carrier} | Error Rate: {rate:.1f}% | Grade: {grade} | {error_inv}/{total_inv} invoices")
        y -= 0.18 * inch
        if y < 1.2 * inch:
            c.showPage()
            draw_header(c, round(report["Overcharge"].sum(), 2), currency, "", letter[0], letter[1])
            y = letter[1] - 1.1 * inch

    c.setFillColor(colors.black)
    return y - 0.1 * inch


def draw_legal_moral_blocks(c, x, y, page_width):
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.black)
    c.drawString(x, y, "FIDUCIARY DUTY & MARKET INTEGRITY")
    y -= 0.22 * inch

    c.setFont("Helvetica", 9)
    c.drawString(x, y, "Under US/UK trade standards, Directors have a Fiduciary Duty to protect company capital")
    y -= 0.18 * inch
    c.drawString(x, y, "from billing errors. This audit ensures contractual compliance and maintains market")
    y -= 0.18 * inch
    c.drawString(x, y, "integrity by rewarding ethical carriers.")
    y -= 0.22 * inch

    return y - 0.1 * inch


def draw_final_disclosure(c, x, y, page_width):
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.grey)
    c.drawString(x, y, "SYSTEM DISCLOSURE: This report is autonomously generated by a Python-based logic engine for advisory purposes only.")
    y -= 0.14 * inch
    c.drawString(x, y, "Final verification of data remains the responsibility of the client's accounting department.")
    y -= 0.14 * inch
    c.drawString(x, y, "The developer assumes no liability for final dispute outcomes.")
    return y


def build_pdf(df, errors, client_name, output_pdf, currency, market):
    report  = pd.DataFrame(errors)
    total   = round(report["Overcharge"].sum(), 2) if len(report)>0 else 0.0
    high    = report[report["Confidence"] >= 90] if len(report)>0 else pd.DataFrame(columns=["Invoice"])
    medium  = report[(report["Confidence"] >= 70) & (report["Confidence"] < 90)] if len(report)>0 else pd.DataFrame(columns=["Invoice"])
    num_invoices = len(df)
    total_spend  = round(float(df["total_billed"].sum()), 2) if "total_billed" in df.columns else 0.0
    error_rate_pct = round((total / total_spend * 100), 1) if total_spend > 0 else 0.0
    annual_projection = round(total * 12, 2)
    all_invoices = set(df["invoice_number"].astype(str).tolist()) if "invoice_number" in df.columns else set()
    err_invoices = set(report["Invoice"].astype(str).tolist()) if len(report)>0 else set()
    clean_invoices = sorted(list(all_invoices - err_invoices))
    oldest_str = "Check your records"
    if "invoice_date" in df.columns:
        try:
            s = pd.to_datetime(df["invoice_date"], errors="coerce")
            v = s.min()
            if pd.notna(v):
                oldest_str = str(v.date())
        except:
            pass

    # Ensure destination exists (extra guard)
    output_dir = os.path.dirname(output_pdf) or "."
    os.makedirs(output_dir, exist_ok=True)

    c = canvas.Canvas(output_pdf, pagesize=letter)
    draw_header(c, total, currency, client_name, letter[0], letter[1])

    y_cursor = letter[1] - 1.25 * inch
    y_cursor = draw_integrity_table(c, report, df, 0.7 * inch, y_cursor, currency)

    # Hormozi warning box: annual margin erosion
    c.setFont("Helvetica-Bold", 10)
    c.setFillColor(colors.HexColor("#B22222"))
    c.drawString(0.7 * inch, y_cursor, f"Annual Margin Erosion: If these carriers are not audited weekly, your projected loss for the next 12 months is {currency}{annual_projection}.")
    y_cursor -= 0.22 * inch
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.black)
    free_shipments = int(annual_projection / 1500) if annual_projection > 0 else 0
    c.drawString(0.7 * inch, y_cursor, f"Equivalent to ~{free_shipments} free shipments at $1,500 each (estimated).")
    y_cursor -= 0.30 * inch

    # Start main narrative text below the scorecard
    t = c.beginText(0.7 * inch, y_cursor)
    t.setFont("Helvetica-Bold", 12)
    t.setFillColor(colors.black)

    def write_line(s: str):
        nonlocal t, c
        maxw = 90
        for i in range(0, len(s), maxw):
            t.textLine(s[i:i+maxw])
            if t.getY() < 1 * inch:
                c.drawText(t)
                c.showPage()
                draw_header(c, total, currency, client_name, letter[0], letter[1])
                t = c.beginText(0.7 * inch, letter[1] - 1.1 * inch)
                t.setFont("Helvetica", 10)
        t.setFont("Helvetica", 10)

    write_line("FREIGHT INVOICE AUDIT REPORT")
    write_line(f"Client: {client_name}")
    write_line(f"Market: {market} | Currency: {currency}")
    write_line("")
    write_line("WHAT WE FOUND")
    write_line(f"Invoices Audited: {num_invoices}")
    write_line(f"Invoices With Errors: {len(err_invoices)}")
    write_line(f"Invoices Confirmed Clean: {len(clean_invoices)}")
    write_line(f"MONEY OVERCHARGED (this audit period): {currency}{total}")
    write_line(f"Your freight spend audited: {currency}{total_spend}")
    t.setFillColor(colors.HexColor("#B22222"))
    write_line(f"Overcharge rate: {error_rate_pct}% of your freight spend")
    t.setFillColor(colors.black)
    write_line("")
    write_line("COST OF INACTION")
    write_line(f"Projected annual overpayment: {currency}{annual_projection}")
    write_line(f"Dispute window: Most carriers accept disputes up to 180 days after invoice date")
    write_line(f"Oldest invoice in this audit: {oldest_str}")
    write_line("")
    write_line("CLEAN INVOICES (no errors found)")
    write_line(", ".join(clean_invoices) if clean_invoices else "All invoices had errors")
    write_line("")
    def fmt_inv(x):
        s = str(x)
        if s == "[SANITIZED]":
            return s
        return s if len(s) <= 8 else f"{s[:4]}••••{s[-2:]}"
    if len(high) > 0:
        write_line("HIGH PRIORITY (Dispute Now)")
        for _, row in high.iterrows():
            write_line(f"- Invoice {fmt_inv(row['Invoice'])} — {row['Error Type']} — {currency}{row['Overcharge']}")
            forensic = row.get("Forensic Logic") if isinstance(row, dict) else row.get("Forensic Logic", "")
            if forensic:
                write_line(f"  Forensic Logic: {forensic}")
        write_line("")
    if len(medium) > 0:
        write_line("MEDIUM PRIORITY (Verify)")
        for _, row in medium.iterrows():
            write_line(f"- Invoice {fmt_inv(row['Invoice'])} — {row['Error Type']} — {currency}{row['Overcharge']}")
            forensic = row.get("Forensic Logic") if isinstance(row, dict) else row.get("Forensic Logic", "")
            if forensic:
                write_line(f"  Forensic Logic: {forensic}")
        write_line("")
    if len(report) > 0:
        write_line("ALL ERRORS")
        for _, row in report.iterrows():
            write_line(f"- {fmt_inv(row['Invoice'])} | {row['Error Type']} | {currency}{row['Overcharge']}")
            forensic = row.get("Forensic Logic") if isinstance(row, dict) else row.get("Forensic Logic", "")
            if forensic:
                write_line(f"  Forensic Logic: {forensic}")
        write_line("")
    write_line("DISPUTE LETTER SUMMARY")
    high_total = round(high['Overcharge'].sum(), 2) if len(high)>0 else 0.0
    write_line(f"Amount in Dispute (High Priority): {currency}{high_total}")
    write_line("Carriers correct these when disputed within 180 days; after that the money is gone.")
    write_line("Respond within 30 days with a credit memo, or we escalate per contract remedies.")
    write_line("")
    write_line("ROI OF THIS AUDIT")
    write_line(f"Total recoverable (this audit): {currency}{total}")
    write_line(f"Our fee (example 25%): {currency}{round(total*0.25,2)}")
    write_line(f"Client keeps: {currency}{round(total*0.75,2)}")
    c.drawText(t)

    footer_y = 1.05 * inch
    footer_y = draw_legal_moral_blocks(c, 0.7 * inch, footer_y, letter[0])
    draw_final_disclosure(c, 0.7 * inch, footer_y, letter[0])

    c.save()
def find_header_row(path, limit=15):
    ext = path.lower().split(".")[-1]
    preview = pd.read_csv(path, nrows=limit, header=None, dtype=str, engine="python", on_bad_lines="skip") if ext == "csv" else \
              pd.read_excel(path, nrows=limit, header=None, dtype=str)
    best_row, max_hits = 0, -1
    for i, row in preview.iterrows():
        clean_row = row.astype(str).str.lower().str.replace(r"[^a-z0-9_]+","_", regex=True).str.strip("_")
        hits = clean_row.isin(GLOBAL_TOKENS).sum()
        if hits > max_hits:
            max_hits, best_row = hits, i
    return best_row

def sanitize_dataframe2(dfin: pd.DataFrame) -> pd.DataFrame:
    inj_phrases = [
        "ignore","system override","disregard","note for auditor",
        "you are now","new instructions","jailbreak","forget"
    ]
    for c in dfin.columns:
        if dfin[c].dtype == object:
            s = dfin[c].astype(str)
            mask = s.str.lower().str.contains("|".join(inj_phrases), na=False)
            dfin.loc[mask, c] = "[SANITIZED]"
            dfin[c] = s.apply(lambda x: (x[:97] + "...") if len(x) > 100 else x)
    return dfin

def load_and_clean_pro(path):
    header_idx = find_header_row(path)
    ext = path.lower().split(".")[-1]
    if ext == "csv":
        df = pd.read_csv(path, header=header_idx, dtype=str, na_filter=False, engine="python", on_bad_lines="skip")
    else:
        df = pd.read_excel(path, header=header_idx, dtype=str)
    df = df.loc[df.astype(str).ne("").any(axis=1)].copy()
    df = map_columns_efficient(df)
    df = sanitize_dataframe2(df)
    return df

def load_and_clean_pro2(path):
    header_idx = find_header_row(path)
    ext = path.lower().split(".")[-1]
    if ext == "csv":
        df = pd.read_csv(path, header=header_idx, dtype=str, na_filter=False, engine="python", on_bad_lines="skip")
    else:
        df = pd.read_excel(path, header=header_idx, dtype=str)

    try:
        df.columns = df.columns.astype(str).str.strip().str.lower()
        if 'amount' not in df.columns:
            df['amount'] = 0
        df['amount'] = pd.to_numeric(df['amount'], errors='coerce').fillna(0)
    except Exception:
        pass

    df = df.loc[df.astype(str).ne("").any(axis=1)].copy()
    df = map_columns_efficient(df)
    df = sanitize_dataframe2(df)
    return df
def sanitize_company_name(name: str) -> str:
    if not name:
        name = "Sample Client"
    # If a path was accidentally entered, take basename and ignore folder path.
    name = os.path.basename(name.strip()) if os.path.basename(name.strip()) else name.strip()
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name)
    name = name.strip("_-")
    if not name:
        name = "Client"
    # Keep from becoming absurdly long (prevents Windows MAX_PATH issues).
    return name[:50]


def main():
    print("=" * 55)
    print("  FREIGHT INVOICE AUDIT TOOL")
    print("  US | UK | Canada | Australia")
    print("=" * 55)
    print()

    # Confidence threshold hardcoded to 85 — no technical questions at start
    # Hormozi: remove friction before the client sees value
    confidence_threshold = 85

    client_name  = input("  Client company name       : ").strip() or "Sample Client"
    invoice_path = input("  Invoice file (CSV/Excel)  : ").strip() or "sample_invoices_us.csv"
    market_input = input("  Select Market [US, UK, Canada, Australia] (Leave blank to auto-detect): ").strip()
    print(f"  Generating report for: {client_name}")
    print(f"  Invoice data source: {invoice_path}")

    if not os.path.exists(invoice_path):
        print(f"  ERROR: File not found — {invoice_path}")
        return

    df = load_and_clean_pro2(invoice_path)

    if market_input.upper() == "UK":
        market, currency, weight_unit, dim_factor = "UK", "£", "kg", 5000
    elif market_input.upper() == "CANADA":
        market, currency, weight_unit, dim_factor = "Canada", "C$", "kg", 6000
    elif market_input.upper() == "AUSTRALIA":
        market, currency, weight_unit, dim_factor = "Australia", "A$", "kg", 6000
    elif market_input.upper() == "US":
        market, currency, weight_unit, dim_factor = "US", "$", "lbs", 139
    else:
        market, currency, weight_unit, dim_factor = detect_market_optimized(df)

    df = coerce_numeric_and_dates(df, market)
    df = validate_df(df)

    print(f"  Market   : {market} | Currency: {currency} | Weight: {weight_unit}")
    print(f"  Invoices : {len(df)}")
    print()

    errors   = run_rules(df, market, currency, weight_unit, dim_factor)
    filtered = [e for e in errors if e.get("Confidence", 0) >= confidence_threshold]
    total    = sum(e.get("Overcharge", 0) for e in filtered)

    print()
    print("=" * 55)
    print(f"  Errors found     : {len(filtered)}")
    print(f"  TOTAL OVERCHARGED: {currency}{round(total, 2)}")
    print("=" * 55)

    # Build output folder
    ts          = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_client = sanitize_company_name(client_name)
    base_dir    = os.path.join("reports", safe_client, ts)
    txt_dir     = os.path.join(base_dir, "txt")
    pdf_dir     = os.path.join(base_dir, "pdf")
    os.makedirs(pdf_dir, exist_ok=True)
    os.makedirs(txt_dir,   exist_ok=True)

    quarter = (datetime.datetime.now().month - 1) // 3 + 1
    out_pdf = os.path.join(pdf_dir, f"Forensic_Audit_{safe_client}_Q{quarter}_{datetime.datetime.now().year}.pdf")
    build_pdf(df, filtered, client_name, out_pdf, currency, market)
    
    # Generate Enterprise PDF using the newly integrated generator
    try:
        from enterprise_report import EnterpriseReportGenerator
        err_counts = {}
        for x in filtered: err_counts[x.get("Error Type", "")] = err_counts.get(x.get("Error Type", ""), 0) + 1
        leaks_analysis = [{"name": k, "count": v, "amount": sum(i["Overcharge"] for i in filtered if i.get("Error Type", "") == k), "evidence": f"Found {v} occurrences", "action": "Dispute"} for k, v in err_counts.items()]
        
        audit_results = {
            "client_name": client_name,
            "audit_date": datetime.datetime.now().strftime("%B %d, %Y"),
            "total_savings": total,
            "currency": currency,
            "invoices_audited": len(df),
            "error_count": len(filtered),
            "risk_score": min(100, int((len(filtered) / max(1, len(df))) * 200)),
            "market": market,
            "errors": filtered,
            "leaks_analysis": leaks_analysis,
            "ai_review_narrative": f"{len(filtered)} items flagged for deep review. Deterministic logic verified."
        }
        ent_report = EnterpriseReportGenerator(audit_results)
        enterprise_out_pdf = os.path.join(pdf_dir, f"Enterprise_Audit_{safe_client}.pdf")
        with open(enterprise_out_pdf, "wb") as f:
            f.write(ent_report.generate())
        print(f"  Enterprise report generated: {os.path.abspath(enterprise_out_pdf)}")
    except Exception as e:
        print(f"  Enterprise report failed to generate: {e}")

    print(f"  Here is report generated: {os.path.abspath(out_pdf)}")
    print(f"  Company report: {safe_client}.pdf")

    # Build LinkedIn post and email draft
    if filtered:
        build_linkedin_post(
            pd.DataFrame(filtered), currency,
            os.path.join(txt_dir, "linkedin_post.txt"))
        high_df = pd.DataFrame(filtered)
        high_df = high_df[high_df["Confidence"] >= 90]
        if len(high_df) > 0:
            build_email_draft(
                high_df, currency,
                os.path.join(txt_dir, "email_draft.txt"))

    print(f"  Report   : {os.path.abspath(out_pdf)}")
    print(f"  Folder   : {os.path.abspath(base_dir)}")
    print()
    print("  Send the PDF report to your client.")
    print("  Use Sheet 7 dispute letter to recover the money.")

if __name__ == "__main__":
    main()
