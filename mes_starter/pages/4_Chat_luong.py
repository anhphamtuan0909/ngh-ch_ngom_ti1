import altair as alt
import pandas as pd
import streamlit as st

from db.database import query_df
from services import quality as Q  # Đổi tên module/hàm nếu dự án đặt khác
from ui import require_role, show_error

st.set_page_config(page_title="Chất lượng", layout="wide")
require_role("Nhân viên QC")
st.title("M5 Quản lý chất lượng")

# =========================================================
# Giao diện nền & thẻ hiển thị (chỉ thêm CSS thẩm mỹ)
# =========================================================
st.markdown(
    """
    <style>
        .stApp {
            background: radial-gradient(circle at top left, #eef4ff 0%, #f8fafc 45%, #f1f5f9 100%);
        }
        div[data-testid="stForm"] {
            background: rgba(255, 255, 255, 0.92);
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 18px 20px;
            box-shadow: 0 6px 20px rgba(15, 23, 42, 0.05);
        }
        div[data-testid="stMetric"] {
            background: rgba(255, 255, 255, 0.92);
            border: 1px solid #e2e8f0;
            border-left: 4px solid #2563eb;
            border-radius: 12px;
            padding: 12px 16px;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
        }
        div[data-testid="stDataFrame"] {
            background: rgba(255, 255, 255, 0.95);
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 6px;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
        }
        .qc-section-card {
            background: rgba(255, 255, 255, 0.88);
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 12px 16px;
            margin-bottom: 10px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Dữ liệu đầu vào cho form & bộ lọc ---
df_lenh = query_df("SELECT ma_lsx FROM lenh_san_xuat ORDER BY ma_lsx DESC")
df_tram = query_df("SELECT ma_tram, ten_tram FROM tram ORDER BY ma_tram")
df_loi = query_df("SELECT * FROM ma_loi")  # Kiểm tra tên cột lọc theo trạm (vd: ma_tram)

ds_lenh = df_lenh["ma_lsx"].tolist() if not df_lenh.empty else []
tram_map = (
    dict(zip(df_tram["ma_tram"], df_tram["ma_tram"] + " - " + df_tram["ten_tram"]))
    if not df_tram.empty
    else {}
)
ds_tram = list(tram_map.keys())

# =========================================================
# 1. Form ghi kết quả kiểm tra
# =========================================================
st.subheader("1. Ghi kết quả kiểm tra chất lượng")

# Chọn trạm bên ngoài form để danh sách mã lỗi cập nhật ngay khi đổi trạm
tram_chon = st.selectbox(
    "Trạm kiểm tra",
    options=ds_tram,
    format_func=lambda x: tram_map.get(x, x),
    key="qc_tram_chon",
)

# Lọc mã lỗi theo trạm (nếu bảng ma_loi có cột ma_tram; nếu không có thì lấy toàn bộ)
if not df_loi.empty and "ma_tram" in df_loi.columns:
    df_loi_loc = df_loi[df_loi["ma_tram"] == tram_chon]
    if df_loi_loc.empty:
        df_loi_loc = df_loi
else:
    df_loi_loc = df_loi

ds_ma_loi = ["(Không có lỗi)"] + (
    df_loi_loc["ma_loi"].astype(str).tolist() if not df_loi_loc.empty else []
)

with st.form("form_ghi_qc", clear_on_submit=False):
    c1, c2, c3 = st.columns(3)
    with c1:
        ma_lsx = st.selectbox("Lệnh sản xuất", options=ds_lenh)
    with c2:
        so_mau = st.number_input("Số mẫu kiểm tra", min_value=1, step=1, value=10)
    with c3:
        so_dat = st.number_input("Số mẫu đạt", min_value=0, step=1, value=10)

    c4, c5 = st.columns(2)
    with c4:
        ma_loi = st.selectbox("Mã lỗi (lọc theo trạm)", options=ds_ma_loi)
    with c5:
        so_loi = st.number_input("Số lỗi", min_value=0, step=1, value=0)

    ghi_chu = st.text_input("Ghi chú (tùy chọn)")
    submitted = st.form_submit_button("Lưu kết quả kiểm tra", type="primary")

if submitted:
    try:
        loi_gui = None if ma_loi == "(Không có lỗi)" else ma_loi
        # Đổi tên hàm & tham số cho khớp với hàm ghi QC trong services/quality.py của bạn
        Q.record_quality_check(
            ma_lsx=ma_lsx,
            ma_tram=tram_chon,
            so_mau=int(so_mau),
            so_dat=int(so_dat),
            ma_loi=loi_gui,
            so_loi=int(so_loi),
            ghi_chu=ghi_chu.strip() or None,
        )
        st.success("Đã ghi nhận kết quả kiểm tra chất lượng.")
        st.rerun()
    except Exception as e:
        show_error(e)

st.divider()

# =========================================================
# 2. Biểu đồ Pareto: cột số lỗi + đường tỷ lệ tích lũy
# =========================================================
st.subheader("2. Biểu đồ Pareto lỗi")

try:
    df_pareto = Q.pareto_defects()
except Exception as e:
    show_error(e)
    df_pareto = pd.DataFrame()

if df_pareto is None or df_pareto.empty:
    st.info("Chưa có dữ liệu lỗi để vẽ biểu đồ Pareto.")
else:
    # Chuẩn hóa tên cột nếu hàm trả về tên cột khác (ví dụ: ma_loi, so_loi, ty_le_tich_luy)
    col_loi = "ma_loi" if "ma_loi" in df_pareto.columns else df_pareto.columns[0]
    col_sl = "so_loi" if "so_loi" in df_pareto.columns else df_pareto.columns[1]

    df_p = df_pareto.copy()
    if "ty_le_tich_luy" not in df_p.columns:
        total = df_p[col_sl].sum()
        df_p["ty_le_tich_luy"] = (df_p[col_sl].cumsum() / total * 100) if total > 0 else 0.0
    col_cum = "ty_le_tich_luy"

    base = alt.Chart(df_p).encode(
        x=alt.X(f"{col_loi}:N", sort=None, title="Mã lỗi")
    )
    bars = base.mark_bar().encode(
        y=alt.Y(f"{col_sl}:Q", title="Số lỗi"),
        tooltip=[col_loi, col_sl, alt.Tooltip(f"{col_cum}:Q", format=".1f", title="Tích lũy (%)")],
    )
    line = base.mark_line(color="#e11d48", point=True).encode(
        y=alt.Y(f"{col_cum}:Q", title="Tỷ lệ tích lũy (%)", scale=alt.Scale(domain=[0, 100])),
        tooltip=[col_loi, alt.Tooltip(f"{col_cum}:Q", format=".1f", title="Tích lũy (%)")],
    )
    chart = alt.layer(bars, line).resolve_scale(y="independent").properties(height=360)
    st.altair_chart(chart, use_container_width=True)
    st.dataframe(df_p, use_container_width=True)

st.divider()

# =========================================================
# 3. Bảng Q.defect_rate_by_station & cảnh báo đỏ từ Q.quality_alerts
# =========================================================
st.subheader("3. Tỷ lệ lỗi theo trạm & cảnh báo chất lượng")

col_left, col_right = st.columns([3, 2])

with col_left:
    st.markdown("**Tỷ lệ lỗi theo trạm**")
    try:
        df_rate = Q.defect_rate_by_station()
        if df_rate is not None and not df_rate.empty:
            st.dataframe(df_rate, use_container_width=True)
        else:
            st.info("Chưa có dữ liệu tỷ lệ lỗi theo trạm.")
    except Exception as e:
        show_error(e)

with col_right:
    st.markdown("**Cảnh báo chất lượng**")
    try:
        df_alerts = Q.quality_alerts()
        if df_alerts is not None and not df_alerts.empty:
            if isinstance(df_alerts, pd.DataFrame):
                for _, row in df_alerts.iterrows():
                    msg = " | ".join(f"{k}: {v}" for k, v in row.items() if pd.notna(v))
                    st.error(f"Cảnh báo: {msg}")
            elif isinstance(df_alerts, (list, tuple)):
                for item in df_alerts:
                    st.error(f"Cảnh báo: {item}")
            else:
                st.error(f"Cảnh báo: {df_alerts}")
        else:
            st.success("Không có cảnh báo chất lượng bất thường.")
    except Exception as e:
        show_error(e)

# =========================================================
# 4. Phần mở rộng: KPI tổng quan, phân tích 80/20 & tra cứu/xuất dữ liệu
# =========================================================
st.divider()
st.subheader("4. Chỉ số KPI chất lượng & phân tích ưu tiên xử lý (80/20)")

nguong_loi = st.slider("Ngưỡng mục tiêu tỷ lệ lỗi tối đa (%)", min_value=0.5, max_value=20.0, value=5.0, step=0.5)

tong_loi_ext = int(df_p[col_sl].sum()) if ("df_p" in locals() and not df_p.empty and col_sl in df_p.columns) else 0
nhom_80_df = df_p[df_p[col_cum] <= 80.0] if ("df_p" in locals() and not df_p.empty and col_cum in df_p.columns) else pd.DataFrame()
if "df_p" in locals() and not df_p.empty and nhom_80_df.empty:
    nhom_80_df = df_p.iloc[[0]]
so_ma_loi_80 = int(len(nhom_80_df)) if not nhom_80_df.empty else 0

tram_vuot_nguong = 0
ty_le_tb_tram = None
if "df_rate" in locals() and isinstance(df_rate, pd.DataFrame) and not df_rate.empty:
    num_cols = [c for c in df_rate.select_dtypes(include="number").columns if "ma_" not in c.lower()]
    if num_cols:
        rate_col = num_cols[0]
        ty_le_tb_tram = float(df_rate[rate_col].mean())
        tram_vuot_nguong = int((df_rate[rate_col] > nguong_loi).sum())

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.metric("Tổng số lỗi ghi nhận", f"{tong_loi_ext:,}")
with k2:
    st.metric("Nhóm lỗi trọng yếu (~80%)", f"{so_ma_loi_80} mã lỗi")
with k3:
    st.metric(
        "Tỷ lệ lỗi TB theo trạm",
        f"{ty_le_tb_tram:.2f}%" if ty_le_tb_tram is not None else "Chưa có",
    )
with k4:
    st.metric("Trạm vượt ngưỡng mục tiêu", f"{tram_vuot_nguong} trạm")

col_a, col_b = st.columns(2)
with col_a:
    st.markdown("**Danh sách mã lỗi ưu tiên xử lý (quy tắc 80/20)**")
    if not nhom_80_df.empty:
        st.dataframe(nhom_80_df, use_container_width=True)
        st.download_button(
            label="Tải danh sách lỗi ưu tiên (CSV)",
            data=nhom_80_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="uu_tien_xu_ly_loi_80_20.csv",
            mime="text/csv",
        )
    else:
        st.info("Chưa có dữ liệu để xác định nhóm lỗi ưu tiên.")

with col_b:
    st.markdown("**So sánh tỷ lệ lỗi theo trạm với ngưỡng mục tiêu**")
    if "df_rate" in locals() and isinstance(df_rate, pd.DataFrame) and not df_rate.empty and "rate_col" in locals():
        col_tr = "ma_tram" if "ma_tram" in df_rate.columns else df_rate.columns[0]
        df_cmp = df_rate.copy()
        df_cmp["trang_thai_nguong"] = df_cmp[rate_col].apply(
            lambda v: "Vượt ngưỡng" if float(v) > nguong_loi else "Đạt chuẩn"
        )
        chart_cmp = (
            alt.Chart(df_cmp)
            .mark_bar()
            .encode(
                x=alt.X(f"{col_tr}:N", title="Trạm"),
                y=alt.Y(f"{rate_col}:Q", title="Tỷ lệ lỗi (%)"),
                color=alt.Color(
                    "trang_thai_nguong:N",
                    scale=alt.Scale(domain=["Đạt chuẩn", "Vượt ngưỡng"], range=["#16a34a", "#dc2626"]),
                    title="Đánh giá",
                ),
                tooltip=[col_tr, rate_col, "trang_thai_nguong"],
            )
            .properties(height=280)
        )
        rule_nguong = alt.Chart(pd.DataFrame({"nguong": [nguong_loi]})).mark_rule(
            color="#d97706", strokeDash=[5, 5], size=2
        ).encode(y="nguong:Q")
        st.altair_chart(alt.layer(chart_cmp, rule_nguong), use_container_width=True)
    else:
        st.info("Chưa có dữ liệu số tỷ lệ lỗi theo trạm để so sánh ngưỡng.")