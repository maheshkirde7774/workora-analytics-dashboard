import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

st.set_page_config(page_title="Workora Analytics Dashboard", page_icon="📊", layout="wide")

# --- HEADER & SYNTHETIC DATA DISCLAIMER (As required by README) ---
st.title("📊 Workora Business Intelligence & Analytics Dashboard")
st.caption("⚠️ Disclaimer: All records in this dashboard are synthetic and intended solely for analytical learning purposes, not real Workora business results.")

# --- 1. DATA LOADING & AUTOMATED CLEANING PIPELINE ---
@st.cache_data
def load_and_clean_data():
    # Load raw datasets
    traffic = pd.read_csv("web_traffic.csv")
    churn_raw = pd.read_csv("customer_churn.csv")
    market = pd.read_csv("regional_market.csv")
    ab_test = pd.read_csv("checkout_ab_test.csv")

    # Track cleaning metrics for documentation
    cleaning_stats = {
        "churn_raw_rows": len(churn_raw),
        "traffic_raw_rows": len(traffic),
    }

    # Clean web_traffic.csv (Unique SessionID, Date parsing)
    if "SessionID" in traffic.columns:
        traffic = traffic.drop_duplicates(subset=["SessionID"])
    if "Date" in traffic.columns:
        traffic["Date"] = pd.to_datetime(traffic["Date"], errors="coerce")
        traffic = traffic.dropna(subset=["Date"])

    # Clean customer_churn.csv (Duplicates, Missing Values, Outliers as noted in README)
    churn = churn_raw.copy()
    if "CustomerID" in churn.columns:
        churn = churn.drop_duplicates(subset=["CustomerID"])
    
    cleaning_stats["churn_after_dedup"] = len(churn)

    # Handle missing values in numeric & categorical columns
    num_cols_churn = churn.select_dtypes(include=[np.number]).columns
    cat_cols_churn = churn.select_dtypes(exclude=[np.number]).columns

    for col in num_cols_churn:
        churn[col] = churn[col].fillna(churn[col].median())
        # Cap extreme outliers using IQR method (excluding binary 0/1 flags)
        if churn[col].nunique() > 2:
            Q1 = churn[col].quantile(0.25)
            Q3 = churn[col].quantile(0.75)
            IQR = Q3 - Q1
            lower, upper = Q1 - 3 * IQR, Q3 + 3 * IQR
            churn[col] = np.clip(churn[col], lower, upper)

    for col in cat_cols_churn:
        if col != "CustomerID":
            mode_val = churn[col].mode()[0] if not churn[col].mode().empty else "Unknown"
            churn[col] = churn[col].fillna(mode_val)

    cleaning_stats["churn_final_rows"] = len(churn)

    # Clean checkout_ab_test.csv (Unique VisitorID)
    if "VisitorID" in ab_test.columns:
        ab_test = ab_test.drop_duplicates(subset=["VisitorID"])

    return traffic, churn, market, ab_test, cleaning_stats

traffic_df, churn_df, market_df, ab_df, stats = load_and_clean_data()

# Helper function to find column names flexibly (case-insensitive)
def find_col(df, keywords):
    for col in df.columns:
        for kw in keywords:
            if kw.lower() in col.lower():
                return col
    return None

# Detect key columns across datasets
rev_col = find_col(churn_df, ["revenue", "spend", "charge", "amount", "ltv", "sales"]) or find_col(market_df, ["revenue", "demand", "sales", "value"])
region_col_market = find_col(market_df, ["regionname", "region", "city", "country", "location"])
cat_col = find_col(churn_df, ["category", "plan", "tier", "segment", "type"]) or find_col(traffic_df, ["source", "channel", "device", "category"])
churn_flag_col = find_col(churn_df, ["churn", "attrition", "status", "left"])

# --- 2. SIDEBAR DYNAMIC FILTER SLICERS ---
st.sidebar.header("🎛️ Dynamic Filter Slicers")

# Slicer 1: Date Range (from web_traffic.csv)
filtered_traffic = traffic_df.copy()
if "Date" in filtered_traffic.columns:
    min_d, max_d = filtered_traffic["Date"].min().date(), filtered_traffic["Date"].max().date()
    date_range = st.sidebar.date_input("Date Range (Traffic)", [min_d, max_d], min_value=min_d, max_value=max_d)
    if len(date_range) == 2:
        filtered_traffic = filtered_traffic[
            (filtered_traffic["Date"].dt.date >= date_range[0]) &
            (filtered_traffic["Date"].dt.date <= date_range[1])
        ]

# Slicer 2: Region (from regional_market.csv)
filtered_market = market_df.copy()
if region_col_market:
    regions = ["All"] + sorted(filtered_market[region_col_market].dropna().astype(str).unique().tolist())
    selected_region = st.sidebar.selectbox("Select Region", regions)
    if selected_region != "All":
        filtered_market = filtered_market[filtered_market[region_col_market].astype(str) == selected_region]

# Slicer 3: Category / Segment
filtered_churn = churn_df.copy()
if cat_col and cat_col in filtered_churn.columns:
    categories = ["All"] + sorted(filtered_churn[cat_col].dropna().astype(str).unique().tolist())
    selected_cat = st.sidebar.selectbox(f"Select {cat_col}", categories)
    if selected_cat != "All":
        filtered_churn = filtered_churn[filtered_churn[cat_col].astype(str) == selected_cat]

# --- 3. KPI SUMMARY CARDS ---
st.subheader("📌 Key Performance Indicators")
k1, k2, k3, k4 = st.columns(4)

# KPI 1: Total Revenue
if rev_col and rev_col in filtered_churn.columns:
    total_rev = filtered_churn[rev_col].sum()
    avg_ticket = filtered_churn[rev_col].mean()
elif rev_col and rev_col in filtered_market.columns:
    total_rev = filtered_market[rev_col].sum()
    avg_ticket = filtered_market[rev_col].mean()
else:
    total_rev, avg_ticket = 0.0, 0.0

# KPI 2: Active Users / Sessions
active_users = filtered_churn["CustomerID"].nunique() if "CustomerID" in filtered_churn.columns else len(filtered_traffic)

# KPI 3: Churn %
if churn_flag_col:
    if pd.api.types.is_numeric_dtype(filtered_churn[churn_flag_col]):
        churn_pct = filtered_churn[churn_flag_col].mean() * 100
    else:
        churn_pct = (filtered_churn[churn_flag_col].astype(str).str.lower().isin(["yes", "1", "true", "churned"]).mean()) * 100
else:
    churn_pct = 0.0

k1.metric("Total Revenue", f"${total_rev:,.2f}")
k2.metric("Active Customers", f"{active_users:,}")
k3.metric("Churn %", f"{churn_pct:.1f}%")
k4.metric("Avg Ticket Size", f"${avg_ticket:,.2f}")

st.divider()

# --- 4. INTERACTIVE VISUALIZATIONS ---
tab1, tab2, tab3 = st.tabs(["📈 Acquisition & Experiment", "🌍 Regional Demand & Retention", "📝 Data Cleaning & Methodology"])

with tab1:
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Web Traffic & Acquisition Trend")
        if "Date" in filtered_traffic.columns:
            daily_traffic = filtered_traffic.groupby(filtered_traffic["Date"].dt.date).size().reset_index(name="Sessions")
            fig_traffic = px.line(daily_traffic, x="Date", y="Sessions", markers=True, template="plotly_white")
            st.plotly_chart(fig_traffic, use_container_width=True)
            
    with col2:
        st.subheader("Checkout A/B Test Conversion Rate")
        if "Variant" in ab_df.columns and "Converted" in ab_df.columns:
            ab_summary = ab_df.groupby("Variant", as_index=False)["Converted"].mean()
            ab_summary["Conversion Rate (%)"] = ab_summary["Converted"] * 100
            fig_ab = px.bar(
                ab_summary, x="Variant", y="Conversion Rate (%)", color="Variant",
                text_auto=".2f", template="plotly_white"
            )
            st.plotly_chart(fig_ab, use_container_width=True)

with tab2:
    col3, col4 = st.columns(2)
    
    with col3:
        st.subheader("Regional Market Demand Map")
        if "Latitude" in filtered_market.columns and "Longitude" in filtered_market.columns:
            size_col = find_col(filtered_market, ["demand", "revenue", "users", "market", "sales"])
            hover_name = region_col_market if region_col_market else "RegionID"
            fig_map = px.scatter_geo(
                filtered_market,
                lat="Latitude",
                lon="Longitude",
                hover_name=hover_name,
                size=size_col if size_col else None,
                color=hover_name,
                projection="natural earth",
                template="plotly_white"
            )
            st.plotly_chart(fig_map, use_container_width=True)
            
    with col4:
        st.subheader("Customer Churn Breakdown")
        if churn_flag_col:
            churn_counts = filtered_churn[churn_flag_col].value_counts().reset_index()
            churn_counts.columns = ["Status", "Count"]
            fig_churn = px.pie(churn_counts, names="Status", values="Count", hole=0.45, template="plotly_white")
            st.plotly_chart(fig_churn, use_container_width=True)

# --- 5. DOCUMENTATION SECTION (Explicitly requested in README) ---
with tab3:
    st.subheader("Data Cleaning, Assumptions & Methodology")
    st.markdown(f"""
    * **Data Source Disclaimer:** All datasets (`web_traffic.csv`, `customer_churn.csv`, `regional_market.csv`, `checkout_ab_test.csv`) are synthetic Workora learning datasets.
    * **Deduplication:**
      * `customer_churn.csv`: Removed duplicate `CustomerID` records (Raw: **{stats['churn_raw_rows']}** rows → Deduplicated: **{stats['churn_after_dedup']}** rows).
      * `web_traffic.csv` & `checkout_ab_test.csv`: Enforced uniqueness on `SessionID` and `VisitorID`.
    * **Missing Value Imputation:** Numeric nulls in `customer_churn.csv` were imputed using column medians to prevent skew; categorical nulls were filled using mode/Unknown.
    * **Outlier Treatment:** Extreme numeric outliers in `customer_churn.csv` were winsorized/clipped using the $3 \\times \\text{{IQR}}$ boundary rule while preserving binary flags.
    * **Calculated Fields:**
      * `Churn %`: Ratio of churned customers to active filtered customers $\\times 100$.
      * `Conversion Rate (%)`: Mean of `Converted` flag grouped by A/B test `Variant` $\\times 100$.
      * `Avg Ticket Size`: Mean revenue/spend per active customer record.
    """)