import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, desc, asc, text, or_
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime, timedelta
import re
import io
import os
import uuid
from st_aggrid import AgGrid, GridOptionsBuilder, GridUpdateMode, DataReturnMode

# --- Database Setup ---
Base = declarative_base()

class Asset(Base):
    __tablename__ = 'assets'
    id = Column(Integer, primary_key=True)
    name = Column(String)
    department = Column(String)
    category = Column(String) # 固定资产/易耗品
    price = Column(Float)
    quantity = Column(Integer)
    spec = Column(String)
    status = Column(String, default='待审核') # 待审核/正常/驳回
    raw_text = Column(String)
    creator_name = Column(String)
    image_path = Column(String) # Path to uploaded image
    created_at = Column(DateTime, default=datetime.now)

UPLOAD_DIR = os.getenv("ASSET_UPLOAD_DIR", "uploads")
if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)

db_url = os.getenv("ASSET_DB_URL") or os.getenv("DATABASE_URL")
if not db_url:
    db_path = os.getenv("ASSET_DB_PATH", "assets.db")
    dir_name = os.path.dirname(db_path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    db_url = f"sqlite:///{db_path}"

engine = create_engine(db_url, connect_args={"check_same_thread": False} if db_url.startswith("sqlite") else {})
Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)

# Migration: Check if image_path column exists (for existing DBs)
with engine.connect() as conn:
    try:
        conn.execute(text("SELECT image_path FROM assets LIMIT 1"))
    except Exception:
        try:
            conn.execute(text("ALTER TABLE assets ADD COLUMN image_path VARCHAR"))
        except Exception:
            pass

    try:
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_assets_status ON assets(status)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_assets_creator ON assets(creator_name)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_assets_created_at ON assets(created_at)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_assets_department ON assets(department)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_assets_category ON assets(category)"))
    except Exception:
        pass

# --- Helper Functions ---
def smart_parse(text):
    """
    Parses natural language text to extract asset information.
    """
    result = {
        'name': '',
        'department': '',
        'category': '固定资产',
        'price': 0.0,
        'quantity': 1,
        'spec': ''
    }
    
    if not text:
        return result

    # 1. Extract Price
    price_match = re.search(r'(\d+(\.\d+)?)\s*(元|块|CNY)', text, re.IGNORECASE)
    if price_match:
        result['price'] = float(price_match.group(1))
    
    # 2. Extract Quantity
    qty_match = re.search(r'(\d+)\s*(台|个|把|件|套|张)', text)
    if qty_match:
        result['quantity'] = int(qty_match.group(1))

    # 3. Extract Department
    departments = ['研发部', '行政部', '销售部', '财务部', '人事部', '运营部']
    for dept in departments:
        if dept in text:
            result['department'] = dept
            break
            
    # 4. Extract Category
    consumables_keywords = ['纸', '笔', '水', '墨盒', '本子', '胶带', '电池']
    is_consumable = any(keyword in text for keyword in consumables_keywords)
    if is_consumable:
        result['category'] = '易耗品'
    
    # 5. Extract Name
    temp_text = text
    if result['department']:
        temp_text = temp_text.replace(result['department'], '')
    if price_match:
        temp_text = temp_text.replace(price_match.group(0), '')
    if qty_match:
        temp_text = temp_text.replace(qty_match.group(0), '')
    
    stopwords = ['买了', '采购', '申请', '，', ',', '。', '了']
    for w in stopwords:
        temp_text = temp_text.replace(w, ' ')
    
    potential_name = temp_text.strip()
    if potential_name:
        result['name'] = potential_name.split()[0]

    return result

def save_image(uploaded_file):
    if uploaded_file is None:
        return None
    
    file_ext = os.path.splitext(uploaded_file.name)[1] if uploaded_file.name else ".jpg"
    if not file_ext: 
        file_ext = ".jpg"
        
    file_name = f"{uuid.uuid4()}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, file_name)
    
    with open(file_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    
    return file_path

# --- AgGrid 简体中文本地化 ---
AG_GRID_LOCALE_ZH = {
    "sortAscending": "升序",
    "sortDescending": "降序",
    "pinColumn": "固定列",
    "autosizeThisColumn": "自适应此列",
    "autosizeAllColumns": "自适应所有列",
    "groupBy": "按此列分组",
    "unGroupBy": "取消分组",
    "hideColumn": "隐藏列",
    "resetColumns": "重置列",
    "copy": "复制",
    "paste": "粘贴",
    "export": "导出",
    "page": "页",
    "more": "更多",
    "to": "至",
    "of": "共",
    "next": "下一页",
    "last": "末页",
    "first": "首页",
    "previous": "上一页",
    "filterOoo": "筛选...",
    "equals": "等于",
    "lessThan": "小于",
    "greaterThan": "大于",
    "contains": "包含",
    "startsWith": "以...开始",
    "endsWith": "以...结束",
}

# --- UI Configuration ---
st.set_page_config(page_title="企业资产管理", page_icon="🏢", layout="wide", initial_sidebar_state="collapsed")
st.markdown(
    """
    <style>
    .stButton>button {border-radius: 8px; padding: 0.5rem 1rem;}
    .stTextInput>div>div>input, .stNumberInput>div>div>input {border-radius: 8px;}
    .stSelectbox>div>div {border-radius: 8px;}
    .card {border: 1px solid rgba(200,200,200,0.12); border-radius: 12px; padding: 16px;}
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Navigation ---
st.header("🏢 资产管理系统")
page = st.radio("导航", ["员工登记", "财务/管理后台"], horizontal=True)

# --- Employee Page ---
if page == "员工登记":
    st.title("📝 资产登记")
    
    if 'creator_name' not in st.session_state:
        st.session_state.creator_name = ''
    
    creator_name = st.text_input("请输入您的姓名 (用于查询历史记录)", value=st.session_state.creator_name)
    if creator_name:
        st.session_state.creator_name = creator_name

    st.subheader("📸 上传照片 (可选)")
    with st.container(border=True):
        st.caption("可选择拍照或上传图片，支持 PNG/JPG/JPEG")
        use_camera = st.checkbox("使用相机拍照")
        camera_img = st.camera_input("拍照") if use_camera else None
        uploaded_img = st.file_uploader("或上传图片", type=['png', 'jpg', 'jpeg'])
    
    final_image = camera_img if camera_img else uploaded_img
    if final_image is not None:
        with st.container():
            st.caption("图片预览")
            try:
                st.image(final_image, width=240)
            except Exception:
                try:
                    st.image(final_image.getvalue(), width=240)
                except Exception:
                    pass

    tab1, tab2 = st.tabs(["🤖 智能识别", "✍️ 人工录入"])

    with tab1:
        st.markdown("💡 **提示**: 输入如“行政部买了3台电脑，单价5000元”")
        raw_text = st.text_area("一句话描述", height=80, key="smart_input")
        smart_submit = st.button("开始识别", type="primary")
        
        if 'smart_data' not in st.session_state:
            st.session_state.smart_data = {}

        if smart_submit and raw_text:
            st.session_state.smart_data = smart_parse(raw_text)
            st.toast("识别成功！请确认下方信息", icon="✅")

        if st.session_state.smart_data:
            with st.form("smart_confirm_form"):
                defaults = st.session_state.smart_data
                c1, c2, c3 = st.columns(3)
                with c1:
                    name = st.text_input("资产名称", value=defaults.get('name', ''))
                    department = st.selectbox("所属部门", 
                                            ['研发部', '行政部', '销售部', '财务部', '人事部', '运营部'],
                                            index=['研发部', '行政部', '销售部', '财务部', '人事部', '运营部'].index(defaults.get('department', '研发部')) if defaults.get('department') in ['研发部', '行政部', '销售部', '财务部', '人事部', '运营部'] else 0)
                with c2:
                    category = st.selectbox("资产类型", ["固定资产", "易耗品"], 
                                          index=0 if defaults.get('category') == '固定资产' else 1)
                    price = st.number_input("单价 (元)", value=float(defaults.get('price', 0.0)), min_value=0.0)
                with c3:
                    quantity = st.number_input("数量", value=int(defaults.get('quantity', 1)), min_value=1)
                    spec = st.text_input("规格/备注", value=defaults.get('spec', ''))

                submitted = st.form_submit_button("确认提交")
                
                if submitted:
                    if not creator_name:
                        st.error("请先填写顶部的姓名！")
                    elif price <= 0:
                        st.error("单价必须大于0")
                    else:
                        img_path = save_image(final_image)
                        
                        session = Session()
                        try:
                            new_asset = Asset(
                                name=name, department=department, category=category,
                                price=price, quantity=quantity, spec=spec,
                                raw_text=raw_text, creator_name=creator_name, 
                                status='待审核', image_path=img_path
                            )
                            session.add(new_asset)
                            session.commit()
                            try:
                                print({
                                    "event": "asset_created",
                                    "name": name,
                                    "department": department,
                                    "creator": creator_name,
                                    "total": price * quantity,
                                })
                            except Exception:
                                pass
                        except Exception as e:
                            st.error(f"提交失败：{e}")
                        finally:
                            session.close()
                        if 'e' not in locals():
                            st.success("✅ 提交成功！等待管理员审核。")
                            st.session_state.smart_data = {}
                            st.rerun()

    with tab2:
        with st.form("manual_form"):
            c1, c2, c3 = st.columns(3)
            with c1:
                m_name = st.text_input("资产名称")
                m_department = st.selectbox("所属部门", ['研发部', '行政部', '销售部', '财务部', '人事部', '运营部'], key="m_dept")
            with c2:
                m_category = st.selectbox("资产类型", ["固定资产", "易耗品"], key="m_cat")
                m_price = st.number_input("单价 (元)", min_value=0.0, key="m_price")
            with c3:
                m_quantity = st.number_input("数量", min_value=1, value=1, key="m_qty")
                m_spec = st.text_input("规格/备注", key="m_spec")
            
            m_submit = st.form_submit_button("提交")
            
            if m_submit:
                if not creator_name:
                    st.error("请先填写顶部的姓名！")
                elif not m_name:
                    st.error("请填写资产名称")
                elif m_price <= 0:
                    st.error("单价必须大于0")
                else:
                    img_path = save_image(final_image)
                    
                    session = Session()
                    try:
                        new_asset = Asset(
                            name=m_name, department=m_department, category=m_category,
                            price=m_price, quantity=m_quantity, spec=m_spec,
                            raw_text="人工录入", creator_name=creator_name, 
                            status='待审核', image_path=img_path
                        )
                        session.add(new_asset)
                        session.commit()
                        try:
                            print({
                                "event": "asset_created",
                                "name": m_name,
                                "department": m_department,
                                "creator": creator_name,
                                "total": m_price * m_quantity,
                            })
                        except Exception:
                            pass
                    except Exception as e:
                        st.error(f"提交失败：{e}")
                    finally:
                        session.close()
                    if 'e' not in locals():
                        st.success("✅ 提交成功！等待管理员审核。")
                        st.rerun()

    if creator_name:
        st.divider()
        with st.expander(f"📋 {creator_name} 的提交记录 (最近5条)", expanded=True):
            session = Session()
            history = session.query(Asset).filter(Asset.creator_name == creator_name)\
                      .order_by(desc(Asset.created_at)).limit(5).all()
            session.close()
            
            if history:
                for item in history:
                    c1, c2, c3 = st.columns([1, 3, 1])
                    with c1:
                        if item.image_path and os.path.exists(item.image_path):
                            st.image(item.image_path, width=80)
                        else:
                            st.text("无图")
                    with c2:
                        st.markdown(f"**{item.name}** ({item.status})")
                        st.caption(f"{item.created_at.strftime('%Y-%m-%d %H:%M')} | ¥{item.price * item.quantity:,.2f}")
                    with c3:
                        st.caption(item.department)
                    st.divider()
            else:
                st.info("暂无提交记录")

# --- Admin Page ---
elif page == "财务/管理后台":
    st.title("🔐 财务/管理后台")
    
    admin_password = os.getenv("ASSET_ADMIN_PASSWORD", "admin")
    if 'admin_authed' not in st.session_state:
        st.session_state.admin_authed = False

    if not st.session_state.admin_authed:
        with st.form("admin_login_form"):
            input_pwd = st.text_input("管理员密码", type="password")
            login = st.form_submit_button("登录")
            if login:
                if input_pwd == admin_password:
                    st.session_state.admin_authed = True
                    st.success("登录成功")
                    st.rerun()
                else:
                    st.error("密码错误")

    if st.session_state.admin_authed:
        top_a, top_b = st.columns([4,1])
        with top_b:
            if st.button("退出登录"):
                st.session_state.admin_authed = False
                st.rerun()
        
        session = Session()
        session = Session()
        
        # --- Metrics ---
        # Only count '正常' assets for stats
        valid_assets_query = session.query(Asset).filter(Asset.status == '正常')
        valid_assets = valid_assets_query.all()
        
        total_assets = sum([a.quantity for a in valid_assets])
        total_value = sum([a.price * a.quantity for a in valid_assets])
        pending_count = session.query(Asset).filter(Asset.status == '待审核').count()
        
        m1, m2, m3 = st.columns(3)
        m1.metric("📦 有效资产总数", total_assets)
        m2.metric("💰 有效资产总值", f"¥{total_value:,.2f}")
        m3.metric("⏳ 待审核申请", pending_count, delta_color="inverse")
        
        st.divider()

        with st.expander("🛠️ 系统状态", expanded=False):
            st.caption("用于部署排查与环境确认")
            st.write({
                "db_url": db_url,
                "upload_dir": UPLOAD_DIR,
                "upload_dir_exists": os.path.exists(UPLOAD_DIR),
                "upload_dir_writable": os.access(UPLOAD_DIR, os.W_OK),
                "render_service_id": os.getenv("RENDER_SERVICE_ID"),
                "render_instance_id": os.getenv("RENDER_INSTANCE_ID"),
            })
            if db_url.startswith("sqlite"):
                try:
                    db_path_display = db_url.split("sqlite:///")[-1]
                    st.write({"sqlite_path": db_path_display, "sqlite_exists": os.path.exists(db_path_display)})
                except Exception:
                    pass



        # --- Review Queue ---
        st.subheader("📋 审核队列")
        pending_assets = session.query(Asset).filter(Asset.status == '待审核').all()
        
        if not pending_assets:
            st.success("🎉 所有申请已处理完毕！")
        else:
            for asset in pending_assets:
                with st.container(border=True):
                    c1, c2, c3, c4 = st.columns([1, 2, 1, 1])
                    with c1:
                        if asset.image_path and os.path.exists(asset.image_path):
                            st.image(asset.image_path, use_container_width=True)
                        else:
                            st.markdown("🖼️ *无图片*")
                    with c2:
                        st.markdown(f"**{asset.name}** ({asset.category})")
                        st.caption(f"申请人: {asset.creator_name} | 部门: {asset.department}")
                        st.caption(f"说明: {asset.raw_text}")
                        st.markdown(f"数量: **{asset.quantity}** | 单价: **¥{asset.price:,.2f}**")
                        st.markdown(f"总价: **¥{asset.price * asset.quantity:,.2f}**")
                    with c3:
                        if st.button("✅ 通过", key=f"approve_{asset.id}", use_container_width=True):
                            asset.status = '正常'
                            session.commit()
                            st.rerun()
                    with c4:
                        if st.button("❌ 驳回", key=f"reject_{asset.id}", type="primary", use_container_width=True):
                            asset.status = '驳回'
                            session.commit()
                            st.rerun()

        st.divider()



        # --- All Data Management (Paginated) ---
        st.subheader("🧾 最近10条记录（全部状态）")
        recent_assets = session.query(Asset).order_by(desc(Asset.created_at)).limit(10).all()
        if recent_assets:
            df_recent = pd.DataFrame([{
                'ID': a.id,
                '名称': a.name,
                '部门': a.department,
                '类型': a.category,
                '单价': a.price,
                '数量': a.quantity,
                '总价': a.price * a.quantity,
                '状态': a.status,
                '申请人': a.creator_name,
                '时间': a.created_at
            } for a in recent_assets])
            gb_recent = GridOptionsBuilder.from_dataframe(df_recent)
            gb_recent.configure_default_column(filter=True, sortable=True, resizable=True)
            recent_options = gb_recent.build()
            recent_options["localeText"] = AG_GRID_LOCALE_ZH
            AgGrid(
                df_recent,
                gridOptions=recent_options,
                fit_columns_on_grid_load=True,
                update_mode=GridUpdateMode.NO_UPDATE,
                data_return_mode=DataReturnMode.FILTERED,
            )
        else:
            st.info("暂无记录")
        st.divider()
        st.subheader("🗄️ 全量数据管理")
        
        c_filters = st.container()
        with c_filters:
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                search_kw = st.text_input("关键词", key="filter_kw")
                sel_status = st.multiselect("状态", ["待审核", "正常", "驳回", "报废"], key="filter_status")
            with fc2:
                sel_dept = st.multiselect("部门", ['研发部', '行政部', '销售部', '财务部', '人事部', '运营部'], key="filter_dept")
                sel_cat = st.multiselect("类型", ["固定资产", "易耗品"], key="filter_cat")
            with fc3:
                creator_kw = st.text_input("申请人", key="filter_creator")
                img_opt = st.selectbox("图片", ["全部", "有图", "无图"], index=0, key="filter_img")
        
        fc_price, fc_time, fc_sort = st.columns(3)
        with fc_price:
            min_price = st.number_input("最小单价", min_value=0.0, value=0.0, step=1.0, key="filter_min_price")
            max_price = st.number_input("最大单价", min_value=0.0, value=0.0, step=1.0, key="filter_max_price")
        with fc_time:
            date_range = st.date_input("时间范围", [], key="filter_date_range")
        with fc_sort:
            sort_field = st.selectbox("排序字段", ["时间", "总价", "单价"], index=0, key="filter_sort_field")
            sort_order = st.selectbox("排序", ["降序", "升序"], index=0, key="filter_sort_order")

        query = session.query(Asset)
        if sel_status:
            query = query.filter(Asset.status.in_(sel_status))
        if sel_dept:
            query = query.filter(Asset.department.in_(sel_dept))
        if sel_cat:
            query = query.filter(Asset.category.in_(sel_cat))
        if creator_kw:
            query = query.filter(Asset.creator_name.like(f"%{creator_kw}%"))
        if search_kw:
            query = query.filter(or_(Asset.name.like(f"%{search_kw}%"), Asset.spec.like(f"%{search_kw}%"), Asset.raw_text.like(f"%{search_kw}%")))
        if min_price and min_price > 0:
            query = query.filter(Asset.price >= min_price)
        if max_price and max_price > 0:
            query = query.filter(Asset.price <= max_price)
        if isinstance(date_range, list) and len(date_range) == 2:
            start_dt = datetime.combine(date_range[0], datetime.min.time())
            end_dt = datetime.combine(date_range[1], datetime.max.time())
            query = query.filter(Asset.created_at.between(start_dt, end_dt))
        if img_opt == "有图":
            query = query.filter(Asset.image_path.isnot(None))
        elif img_opt == "无图":
            query = query.filter(Asset.image_path.is_(None))

        if sort_field == "时间":
            sort_expr = Asset.created_at
        elif sort_field == "总价":
            sort_expr = Asset.price * Asset.quantity
        else:
            sort_expr = Asset.price
        order_expr = desc(sort_expr) if sort_order == "降序" else asc(sort_expr)

        total_count = query.count()
        
        if total_count > 0:
            # Pagination Logic
            items_per_page = 10
            total_pages = (total_count - 1) // items_per_page + 1
            
            c_page, c_info = st.columns([1, 4])
            with c_page:
                current_page = st.number_input("页码", min_value=1, max_value=total_pages, value=1)
            with c_info:
                st.info(f"共 {total_count} 条记录，当前第 {current_page} / {total_pages} 页")
            
            offset = (current_page - 1) * items_per_page
            page_assets = query.order_by(order_expr).offset(offset).limit(items_per_page).all()
            
            df = pd.DataFrame([{
                'ID': a.id,
                '名称': a.name,
                '部门': a.department,
                '类型': a.category,
                '单价': a.price,
                '数量': a.quantity,
                '总价': a.price * a.quantity,
                '状态': a.status,
                '申请人': a.creator_name,
                '图片': "有" if a.image_path else "无",
                '时间': a.created_at
            } for a in page_assets])
            
            gb = GridOptionsBuilder.from_dataframe(df)
            gb.configure_default_column(editable=True, filter=True, sortable=True, resizable=True)
            gb.configure_column("ID", editable=False)
            gb.configure_column("总价", editable=False)
            gb.configure_column("时间", editable=False)
            gb.configure_column("申请人", editable=False)
            gb.configure_column("图片", editable=False)
            gb.configure_column("状态", editable=True, cellEditor="agSelectCellEditor", cellEditorParams={"values": ["待审核", "正常", "驳回", "报废"]})
            grid_options = gb.build()
            grid_options["localeText"] = AG_GRID_LOCALE_ZH
            grid_response = AgGrid(
                df,
                gridOptions=grid_options,
                fit_columns_on_grid_load=True,
                update_mode=GridUpdateMode.MODEL_CHANGED,
                data_return_mode=DataReturnMode.FILTERED_AND_SORTED,
                key=f"editor_{current_page}",
            )
            edited_df = grid_response["data"]

            save_clicked = st.button("💾 保存更改", type="primary", key=f"save_{current_page}")
            if save_clicked:
                changed_count = 0
                edited_map = {row['ID']: row for _, row in edited_df.iterrows()}
                for _, orig in df.iterrows():
                    rid = orig['ID']
                    new = edited_map.get(rid)
                    if not new:
                        continue
                    if (
                        orig['状态'] != new['状态'] or
                        orig['名称'] != new['名称'] or
                        orig['部门'] != new['部门'] or
                        orig['类型'] != new['类型'] or
                        orig['单价'] != new['单价'] or
                        orig['数量'] != new['数量']
                    ):
                        asset = session.query(Asset).filter(Asset.id == rid).first()
                        if asset:
                            asset.status = new['状态']
                            asset.name = new['名称']
                            asset.department = new['部门']
                            asset.category = new['类型']
                            asset.price = new['单价']
                            asset.quantity = new['数量']
                            changed_count += 1
                if changed_count > 0:
                    session.commit()
                    st.toast(f"数据已更新（{changed_count}条）", icon="💾")
                    st.rerun()
                else:
                    st.toast("无更改需要保存", icon="ℹ️")
            
            if st.button("📥 导出全部数据为 Excel"):
                all_data = query.order_by(order_expr).all()
                df_all = pd.DataFrame([{
                    'ID': a.id,
                    '名称': a.name,
                    '部门': a.department,
                    '类型': a.category,
                    '单价': a.price,
                    '数量': a.quantity,
                    '总价': a.price * a.quantity,
                    '状态': a.status,
                    '申请人': a.creator_name,
                    '图片': "有" if a.image_path else "无",
                    '时间': a.created_at
                } for a in all_data])
                
                buffer = io.BytesIO()
                with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                    df_all.to_excel(writer, index=False, sheet_name='Assets')
                
                st.download_button(
                    label="点击下载 Excel",
                    data=buffer.getvalue(),
                    file_name=f"assets_export_{datetime.now().strftime('%Y%m%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
        else:
            st.info("未找到符合条件的记录")
        
        
        st.divider()

        # --- Data Insights (Charts) ---
        if valid_assets:
            st.subheader("📊 数据洞察")
            
            # Prepare Data
            data = [{
                'department': a.department,
                'category': a.category,
                'total_price': a.price * a.quantity,
                'created_at': a.created_at
            } for a in valid_assets]
            df_chart = pd.DataFrame(data)
            
            c1, c2 = st.columns(2)
            
            with c1:
                st.markdown("**各部门资产总值**")
                dept_spend = df_chart.groupby('department')['total_price'].sum().reset_index()
                st.bar_chart(dept_spend, x='department', y='total_price', color='department')
                
            with c2:
                st.markdown("**资产类型分布**")
                cat_count = df_chart['category'].value_counts()
                st.bar_chart(cat_count) # Simple count bar chart

        session.close()

    
