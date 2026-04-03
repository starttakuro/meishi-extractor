"""
app.py  ──  名刺・名簿データ抽出アプリ（Streamlit）
===============================================
起動コマンド:
    streamlit run app.py
"""

import io
import os
from datetime import date

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from utils.extractor import COLUMNS, extract_from_image
from utils.file_processor import process_uploaded_file

# ── 環境変数ロード（.env が存在すれば読み込む） ───────────────────────
load_dotenv()

# ── ページ設定 ───────────────────────────────────────────────────────
st.set_page_config(
    page_title="名刺データ抽出アプリ",
    page_icon="📇",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── カスタム CSS（テーブルを見やすく） ──────────────────────────────
st.markdown(
    """
    <style>
    .stDataFrame { border: 1px solid #ddd; border-radius: 6px; }
    .result-count { font-size: 0.9rem; color: #555; margin-top: -0.5rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ═══════════════════════════════════════════════════════════════════════
# サイドバー：設定パネル
# ═══════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.header("⚙️ 設定")

    # API キー（.env の ANTHROPIC_API_KEY があれば自動入力）
    default_key = os.getenv("ANTHROPIC_API_KEY", "")
    api_key = st.text_input(
        "Anthropic API Key",
        value=default_key,
        type="password",
        help="Anthropic コンソールで取得した API キーを入力してください。",
        placeholder="sk-ant-...",
    )

    # モデル選択
    model = st.selectbox(
        "使用モデル",
        options=["claude-opus-4-6", "claude-sonnet-4-6"],
        index=0,
        help="Opus は精度重視、Sonnet は速度・コスト重視。",
    )

    st.divider()
    st.caption("**対応ファイル形式**")
    st.caption("🖼 JPEG / PNG（名刺画像）")
    st.caption("📄 PDF（名簿・スキャン文書）")
    st.divider()
    st.caption("**抽出カラム**")
    for col in COLUMNS:
        st.caption(f"• {col}")

# ═══════════════════════════════════════════════════════════════════════
# メインエリア
# ═══════════════════════════════════════════════════════════════════════
st.title("📇 名刺・名簿データ抽出アプリ")
st.markdown(
    "名刺や名簿の **画像 / PDF** をアップロードすると、Claude AI が情報を自動抽出して"
    "テーブル形式で表示します。抽出後は **CSV / Excel** でダウンロードできます。"
)

st.divider()

# ── STEP 1: ファイルアップロード ────────────────────────────────────
st.subheader("① ファイルをアップロード")

uploaded_files = st.file_uploader(
    "ファイルをここにドラッグ＆ドロップ、またはクリックして選択",
    type=["jpg", "jpeg", "png", "pdf"],
    accept_multiple_files=True,
    label_visibility="collapsed",
)

if uploaded_files:
    st.success(f"✅ {len(uploaded_files)} 件のファイルを受け付けました。")
    with st.expander("アップロードファイル一覧を確認"):
        for f in uploaded_files:
            icon = "📄" if f.name.lower().endswith(".pdf") else "🖼"
            st.write(f"{icon} **{f.name}** （{f.size / 1024:.1f} KB）")

st.divider()

# ── STEP 2: 抽出実行 ────────────────────────────────────────────────
st.subheader("② データ抽出を実行")

col_btn, col_hint = st.columns([1, 3])
with col_btn:
    run_btn = st.button(
        "🔍 抽出スタート",
        type="primary",
        use_container_width=True,
        disabled=not (uploaded_files and api_key),
    )
with col_hint:
    if not api_key:
        st.warning("⬅ サイドバーに API キーを入力してください。")
    elif not uploaded_files:
        st.info("⬆ ファイルをアップロードしてください。")

if run_btn:
    if not api_key:
        st.error("API キーが入力されていません。サイドバーから設定してください。")
        st.stop()
    if not uploaded_files:
        st.error("ファイルが選択されていません。")
        st.stop()

    all_records: list[dict] = []
    errors: list[str] = []

    progress_bar = st.progress(0.0, text="処理を開始しています…")
    status = st.empty()
    total = len(uploaded_files)

    for i, uf in enumerate(uploaded_files):
        status.info(f"🔄 処理中 ({i + 1}/{total})：{uf.name}")
        try:
            pages = process_uploaded_file(uf)
        except Exception as e:
            errors.append(f"{uf.name}：ファイル読み込みエラー → {e}")
            progress_bar.progress((i + 1) / total)
            continue

        for page_idx, img_data in enumerate(pages):
            page_label = f"（ページ {page_idx + 1}）" if len(pages) > 1 else ""
            status.info(f"🤖 AI 解析中 ({i + 1}/{total})：{uf.name}{page_label}")
            try:
                records = extract_from_image(img_data, api_key, model)
                all_records.extend(records)
            except Exception as e:
                errors.append(f"{uf.name}{page_label}：API エラー → {e}")

        progress_bar.progress((i + 1) / total)

    progress_bar.empty()
    status.empty()

    # エラー表示
    if errors:
        with st.expander(f"⚠️ {len(errors)} 件のエラーが発生しました", expanded=True):
            for err in errors:
                st.error(err)

    # 結果をセッションに保存
    if all_records:
        st.session_state["extracted_df"] = pd.DataFrame(all_records)[COLUMNS]
        st.success(f"🎉 **{len(all_records)} 件**のデータを抽出しました！")
        st.rerun()
    else:
        st.warning("データを抽出できませんでした。ファイルや API キーを確認してください。")

st.divider()

# ── STEP 3: 抽出結果テーブル ────────────────────────────────────────
st.subheader("③ 抽出結果プレビュー")

if "extracted_df" in st.session_state:
    df: pd.DataFrame = st.session_state["extracted_df"]

    st.markdown(f'<p class="result-count">合計 {len(df)} 件</p>', unsafe_allow_html=True)

    # 編集可能テーブル
    edited_df = st.data_editor(
        df,
        use_container_width=True,
        num_rows="dynamic",
        hide_index=True,
        key="data_editor",
    )
    st.caption("💡 セルをクリックすると直接編集できます。行の追加・削除も可能です。")

    # 編集済みデータを保持
    st.session_state["final_df"] = edited_df

    st.divider()

    # ── STEP 4: ダウンロード ─────────────────────────────────────────
    st.subheader("④ ダウンロード")

    today_label = date.today().strftime("%Y%m%d")
    dl_col1, dl_col2 = st.columns(2)

    # CSV ダウンロード
    with dl_col1:
        csv_bytes = edited_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        st.download_button(
            label="📥 CSV でダウンロード",
            data=csv_bytes,
            file_name=f"名刺データ_{today_label}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        st.caption("Excel / Google スプレッドシートで開けます（BOM 付き UTF-8）。")

    # Excel ダウンロード
    with dl_col2:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            edited_df.to_excel(writer, index=False, sheet_name="名刺データ")
            # 列幅を自動調整
            ws = writer.sheets["名刺データ"]
            for col_cells in ws.columns:
                max_len = max(
                    (len(str(cell.value)) if cell.value else 0) for cell in col_cells
                )
                ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 40)

        st.download_button(
            label="📥 Excel でダウンロード",
            data=buf.getvalue(),
            file_name=f"名刺データ_{today_label}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        st.caption("列幅が自動調整された .xlsx ファイルです。")

    st.divider()

    # リセットボタン
    if st.button("🗑️ データをクリアして最初からやり直す", type="secondary"):
        for key in ["extracted_df", "final_df", "data_editor"]:
            st.session_state.pop(key, None)
        st.rerun()

else:
    st.info("ファイルをアップロードして「抽出スタート」を押すと、ここに結果が表示されます。")

# ── フッター ──────────────────────────────────────────────────────────
st.markdown("---")
st.caption("Powered by Anthropic Claude Vision API × Streamlit")
