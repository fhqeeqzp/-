import tkinter as tk
from tkinter import messagebox, filedialog
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
import requests
from bs4 import BeautifulSoup
import pandas as pd
import json
import threading
import re
from datetime import datetime
import time
import os
import sys

# 新网站地址
BASE_URL = "https://fwpt.zjt.ln.gov.cn/gczj"
SEARCH_URL = f"{BASE_URL}/gczj/oldJgk/api/search.xhtml?selType=dz"
SHOW_URL = f"{BASE_URL}/gczj/oldJgk/api/show.xhtml?selType=dz"
CLLB_API_URL = f"{BASE_URL}/gczj/cllbDict/api/getData.xhtml"


class MaterialPriceScraper:
    def __init__(self, root):
        self.root = root
        self.root.title("辽宁省网刊价格数据提取工具")
        self.root.geometry("900x700")

        # 设置现代扁平化无边框窗口样式
        self.root.overrideredirect(True)
        self.root.configure(bg="#f0f0f0")

        # 初始化变量
        self.session = None
        self.is_connected = False
        self.city_mapping = {}
        self.date_list = []  # [(code, name), ...] 如 ("2026-06-01 00:00:00", "2026年6月")
        self.category_mapping = {}  # {code: name}
        self.selected_city = ""
        self.selected_date = ""
        self.selected_category = ""
        self.total_pages = 0
        self.total_records = 0
        self.all_data = []
        self.headers = []

        # 参数变更跟踪变量
        self.current_city = ""
        self.current_date = ""
        self.current_category = ""
        
        # JMesa分页相关
        self.jmesa_id = None

        # 窗口拖动相关变量
        self.start_x = 0
        self.start_y = 0
        self.dragging = False

        # 获取可执行文件所在目录
        if getattr(sys, 'frozen', False):
            self.exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        else:
            self.exe_dir = os.path.dirname(os.path.abspath(__file__))
        self.temp_dir = os.path.join(self.exe_dir, "TEMP")
        os.makedirs(self.temp_dir, exist_ok=True)

        self.root.protocol("WM_DELETE_WINDOW", self.close_window)

        self.create_ui()
        self.setup_window_controls()

    def setup_window_controls(self):
        self.root.bind("<Button-1>", self.start_drag)
        self.root.bind("<B1-Motion>", self.drag_window)
        self.root.bind("<ButtonRelease-1>", self.stop_drag)

    def start_drag(self, event):
        self.start_x = event.x
        self.start_y = event.y
        self.dragging = True

    def drag_window(self, event):
        if self.dragging:
            x = self.root.winfo_x() + event.x - self.start_x
            y = self.root.winfo_y() + event.y - self.start_y
            self.root.geometry(f"+{x}+{y}")

    def stop_drag(self, event):
        self.dragging = False

    def create_ui(self):
        # 标题栏
        title_frame = tk.Frame(self.root, height=40, bg="#0d6efd")
        title_frame.pack(fill=tk.X, pady=0, padx=0)
        title_frame.bind("<Button-1>", self.start_drag)
        title_frame.bind("<B1-Motion>", self.drag_window)
        title_frame.bind("<ButtonRelease-1>", self.stop_drag)

        title_label = tk.Label(title_frame, text="辽宁省网刊价格数据提取工具", font=("微软雅黑", 11, "bold"), fg="#ffffff", bg="#0d6efd")
        title_label.pack(side=tk.LEFT, padx=15, pady=8)
        title_label.bind("<Button-1>", self.start_drag)
        title_label.bind("<B1-Motion>", self.drag_window)
        title_label.bind("<ButtonRelease-1>", self.stop_drag)

        control_frame = tk.Frame(title_frame, bg="#0d6efd")
        control_frame.pack(side=tk.RIGHT, padx=5, pady=0)
        control_frame.bind("<Button-1>", self.start_drag)
        control_frame.bind("<B1-Motion>", self.drag_window)
        control_frame.bind("<ButtonRelease-1>", self.stop_drag)

        close_btn = tk.Button(control_frame, text="✕", command=self.close_window, width=3, fg="#ffffff", bg="#0d6efd", bd=0, font=("Arial", 10, "bold"))
        close_btn.pack(side=tk.LEFT, padx=2, pady=0)
        close_btn.bind("<Enter>", lambda e: close_btn.config(bg="#dc3545"))
        close_btn.bind("<Leave>", lambda e: close_btn.config(bg="#0d6efd"))

        # 主内容框架
        main_content = ttk.Frame(self.root, padding="20")
        main_content.pack(fill=tk.BOTH, expand=True)

        # 框架1：网站连接
        frame_connect = ttk.LabelFrame(main_content, text="网站连接")
        frame_connect.pack(fill=tk.X, pady=(0, 20), padx=0)
        connect_container = ttk.Frame(frame_connect, padding=15)
        connect_container.pack(fill=tk.X)

        self.connect_btn = ttk.Button(connect_container, text="连接网站", command=self.connect_to_website, bootstyle="success")
        self.connect_btn.pack(side=tk.LEFT, padx=0, pady=0)

        self.connection_status = ttk.Label(connect_container, text="未连接", foreground="#e74c3c")
        self.connection_status.pack(side=tk.LEFT, padx=20, pady=0)

        # 框架2：选择参数
        frame_select = ttk.LabelFrame(main_content, text="选择参数")
        frame_select.pack(fill=tk.X, pady=(0, 20), padx=0)
        select_container = ttk.Frame(frame_select, padding=15)
        select_container.pack(fill=tk.X)

        # 城市选择
        city_label = ttk.Label(select_container, text="城市:")
        city_label.grid(row=0, column=0, padx=(0, 10), pady=5, sticky="w")
        self.city_var = tk.StringVar()
        self.city_combo = ttk.Combobox(select_container, textvariable=self.city_var, state="readonly", width=20)
        self.city_combo.grid(row=0, column=1, padx=(0, 20), pady=5, sticky="w")
        self.city_combo.bind("<<ComboboxSelected>>", self.on_parameter_change)

        # 日期选择（合并年月）
        date_label = ttk.Label(select_container, text="日期:")
        date_label.grid(row=0, column=2, padx=(0, 10), pady=5, sticky="w")
        self.date_var = tk.StringVar()
        self.date_combo = ttk.Combobox(select_container, textvariable=self.date_var, state="readonly", width=20)
        self.date_combo.grid(row=0, column=3, padx=(0, 20), pady=5, sticky="w")
        self.date_combo.bind("<<ComboboxSelected>>", self.on_parameter_change)

        # 材料类别选择
        cat_label = ttk.Label(select_container, text="类别:")
        cat_label.grid(row=0, column=4, padx=(0, 10), pady=5, sticky="w")
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(select_container, textvariable=self.category_var, state="readonly", width=20)
        self.category_combo.grid(row=0, column=5, padx=(0, 0), pady=5, sticky="w")
        self.category_combo.bind("<<ComboboxSelected>>", self.on_parameter_change)

        # 数据处理模块
        frame_processing = ttk.LabelFrame(main_content, text="数据处理")
        frame_processing.pack(fill=tk.X, pady=(0, 20), padx=0)
        processing_container = ttk.Frame(frame_processing, padding=20)
        processing_container.pack(fill=tk.X)

        # 步骤1：数据查询
        step1_frame = ttk.Frame(processing_container)
        step1_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 20))

        step1_label = ttk.Label(step1_frame, text="步骤1: 查询数据", font=("微软雅黑", 10, "bold"))
        step1_label.pack(anchor="w", pady=(0, 10))

        step1_content = ttk.Frame(step1_frame)
        step1_content.pack(fill=tk.X)

        self.query_btn = ttk.Button(step1_content, text="查询数据", command=self.query_data, bootstyle="info")
        self.query_btn.pack(side=tk.LEFT, padx=0, pady=0)

        query_info = ttk.Frame(step1_content)
        query_info.pack(side=tk.LEFT, padx=20, pady=0)

        self.total_pages_label = ttk.Label(query_info, text="总页数: 0")
        self.total_pages_label.pack(side=tk.LEFT, padx=15, pady=0)

        self.total_records_label = ttk.Label(query_info, text="总记录数: 0")
        self.total_records_label.pack(side=tk.LEFT, padx=15, pady=0)

        # 分隔线
        separator = ttk.Separator(processing_container, orient=tk.VERTICAL)
        separator.pack(side=tk.LEFT, fill=tk.Y, padx=10)

        # 步骤2：数据提取
        step2_frame = ttk.Frame(processing_container)
        step2_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 20))

        step2_label = ttk.Label(step2_frame, text="步骤2: 提取数据", font=("微软雅黑", 10, "bold"))
        step2_label.pack(anchor="w", pady=(0, 10))

        step2_content = ttk.Frame(step2_frame)
        step2_content.pack(fill=tk.X)

        self.extract_btn = ttk.Button(step2_content, text="提取数据", command=self.extract_data, bootstyle="warning")
        self.extract_btn.pack(side=tk.LEFT, padx=0, pady=0)

        extract_options = ttk.Frame(step2_content)
        extract_options.pack(side=tk.LEFT, padx=20, pady=0)

        self.extract_all_pages_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(extract_options, text="提取所有页", variable=self.extract_all_pages_var).pack(side=tk.LEFT, padx=0, pady=0)

        # 分隔线
        separator2 = ttk.Separator(processing_container, orient=tk.VERTICAL)
        separator2.pack(side=tk.LEFT, fill=tk.Y, padx=10)

        # 步骤3：数据导出
        step3_frame = ttk.Frame(processing_container)
        step3_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        step3_label = ttk.Label(step3_frame, text="步骤3: 导出数据", font=("微软雅黑", 10, "bold"))
        step3_label.pack(anchor="w", pady=(0, 10))

        step3_content = ttk.Frame(step3_frame)
        step3_content.pack(fill=tk.X)

        self.export_btn = ttk.Button(step3_content, text="导出数据", command=self.export_data, bootstyle="danger")
        self.export_btn.pack(side=tk.LEFT, padx=0, pady=0)

        # 进度和日志
        frame_progress = ttk.LabelFrame(main_content, text="执行进度与日志")
        frame_progress.pack(fill=tk.BOTH, expand=True, pady=(0, 0), padx=0)
        progress_container = ttk.Frame(frame_progress, padding=15)
        progress_container.pack(fill=tk.BOTH, expand=True)

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_container, variable=self.progress_var, maximum=100, bootstyle="info-striped")
        self.progress_bar.pack(fill=tk.X, pady=(0, 15))

        log_container = ttk.Frame(progress_container)
        log_container.pack(fill=tk.BOTH, expand=True)

        log_label = ttk.Label(log_container, text="执行日志:")
        log_label.pack(anchor="w", pady=(0, 10))

        log_frame = ttk.Frame(log_container, borderwidth=1, relief=tk.SOLID)
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(log_frame, wrap="word", height=15, font=("Consolas", 9), bg="#f8f9fa", fg="#212529", bd=0, padx=10, pady=10)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        log_scrollbar = ttk.Scrollbar(log_frame, bootstyle="secondary")
        log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(yscrollcommand=log_scrollbar.set)
        log_scrollbar.config(command=self.log_text.yview)

        self.update_button_states()

    def close_window(self):
        try:
            import shutil
            if os.path.exists(self.temp_dir):
                shutil.rmtree(self.temp_dir)
        except Exception:
            pass
        finally:
            self.root.destroy()

    def update_button_states(self):
        if self.is_connected:
            self.connect_btn.config(state="disabled")
            self.query_btn.config(state="normal")
            self.connection_status.config(text="已连接", foreground="green")
        else:
            self.connect_btn.config(state="normal")
            self.query_btn.config(state="disabled")
            self.extract_btn.config(state="disabled")
            self.export_btn.config(state="disabled")
            self.connection_status.config(text="未连接", foreground="red")

    def log_message(self, message):
        log_colors = {
            "✅": "#008000", "❌": "#ff0000", "⚠️": "#ff8c00",
            "🔄": "#0000ff", "📌": "#800080", "📊": "#008080",
            "️": "#a9a9a9", "📋": "#696969", "🎉": "#ff69b4"
        }

        prefix = message[:2] if message and message[0] in log_colors else ""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"{timestamp} - {message}\n"

        self.log_text.insert(tk.END, log_entry)

        if prefix in log_colors:
            end_pos = self.log_text.index(tk.END)
            start_pos = end_pos + "-1l+0c"
            end_pos = end_pos + "-1c"
            self.log_text.tag_add(prefix, start_pos, end_pos)
            self.log_text.tag_config(prefix, foreground=log_colors[prefix])

        self.log_text.see(tk.END)
        self.root.update_idletasks()

    def on_parameter_change(self, *args):
        current_city = self.city_var.get()
        current_date = self.date_var.get()
        current_category = self.category_var.get()

        if (current_city != self.current_city or
                current_date != self.current_date or
                current_category != self.current_category):

            self.current_city = current_city
            self.current_date = current_date
            self.current_category = current_category

            if self.is_connected:
                self.query_btn.config(state="normal")

            # 重置所有查询相关状态
            self.total_pages = 0
            self.total_records = 0
            self.all_data = []
            self.headers = []
            self.jmesa_id = None  # 重置会话ID，需要重新查询

            self.total_pages_label.config(text="总页数: 0")
            self.total_records_label.config(text="总记录数: 0")

            self.extract_btn.config(state="disabled")
            self.export_btn.config(state="disabled")
            
            self.log_message("📌 参数已变更，请重新查询数据")

    def connect_to_website(self):
        """连接到新网站，获取城市、日期、类别列表"""
        self.connect_btn.config(state="disabled")

        def connect_task():
            max_retries = 3
            retry_count = 0
            timeout = 60

            while retry_count < max_retries:
                try:
                    retry_count += 1
                    self.log_message(f"🔄 正在连接到网站 (第{retry_count}/{max_retries}次尝试)...")

                    self.session = requests.Session()
                    self.session.headers.update({
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                    })

                    # 访问搜索页面
                    self.log_message("📌 访问搜索页面")
                    self.log_message(f"⏱️  超时时间: {timeout}秒")
                    response = self.session.get(SEARCH_URL, timeout=timeout)
                    response.encoding = 'utf-8'

                    if response.status_code != 200:
                        self.log_message(f" 页面访问失败，状态码: {response.status_code}")
                        if retry_count < max_retries:
                            time.sleep(2)
                        continue

                    # 保存调试HTML
                    debug_file_path = os.path.join(self.temp_dir, "search_page_debug.html")
                    with open(debug_file_path, "w", encoding="utf-8") as f:
                        f.write(response.text)

                    soup = BeautifulSoup(response.text, 'html.parser')

                    # 获取城市列表
                    self.get_city_list(soup)

                    # 获取日期列表
                    self.get_date_list(soup)

                    # 获取材料类别列表
                    self.get_category_list(soup)

                    self.log_message("✅ 网站连接成功")
                    self.is_connected = True

                    self.root.after(0, self.update_button_states)
                    return

                except requests.exceptions.Timeout:
                    self.log_message(f"⏱️  连接超时 (第{retry_count}/{max_retries}次)")
                    if retry_count < max_retries:
                        time.sleep(2)
                except requests.exceptions.ConnectionError:
                    self.log_message(f"❌ 网络连接错误 (第{retry_count}/{max_retries}次)")
                    if retry_count < max_retries:
                        time.sleep(2)
                except Exception as e:
                    self.log_message(f"❌ 网站连接失败: {str(e)} (第{retry_count}/{max_retries}次)")
                    if retry_count < max_retries:
                        time.sleep(2)

            self.log_message(f"❌ 网站连接失败，已重试{max_retries}次")
            self.is_connected = False
            self.root.after(0, lambda: self.connect_btn.config(state="normal"))
            self.root.after(0, self.update_button_states)

        thread = threading.Thread(target=connect_task)
        thread.daemon = True
        thread.start()

    def get_city_list(self, soup):
        """从页面中提取城市列表"""
        try:
            self.log_message("🔄 正在获取城市列表...")

            city_select = soup.find('select', {'id': 'areaSelect'})

            if not city_select:
                self.log_message("️  未找到城市选择框，使用默认城市列表")
                city_mapping = {
                    "15": "沈阳市", "16": "大连市", "17": "鞍山市",
                    "21": "抚顺市", "22": "本溪市", "25": "丹东市",
                    "33": "锦州市", "29": "营口市", "34": "阜新市",
                    "35": "辽阳市", "36": "铁岭市", "44": "朝阳市",
                    "45": "盘锦市", "47": "葫芦岛市"
                }
            else:
                city_mapping = {}
                options = city_select.find_all('option')
                for option in options:
                    value = option.get('value', '').strip()
                    text = option.get_text(strip=True)
                    if value and text:
                        city_mapping[value] = text

            self.city_mapping = city_mapping
            city_values = list(city_mapping.values())

            self.log_message(f"✅ 成功获取 {len(city_values)} 个城市")
            self.root.after(0, lambda: self.city_combo.config(values=city_values))
            if city_values:
                self.root.after(0, lambda: self.city_combo.current(0))

        except Exception as e:
            self.log_message(f"❌ 获取城市列表失败: {str(e)}")

    def get_date_list(self, soup):
        """从页面中提取日期列表"""
        try:
            self.log_message("🔄 正在获取日期列表...")

            date_select = soup.find('select', {'id': 'dateSelect'})

            if not date_select:
                self.log_message("️  未找到日期选择框")
                return

            self.date_list = []
            options = date_select.find_all('option')
            for option in options:
                value = option.get('value', '').strip()
                text = option.get_text(strip=True)
                if value and text:
                    self.date_list.append((value, text))

            date_texts = [d[1] for d in self.date_list]
            self.log_message(f"✅ 成功获取 {len(date_texts)} 个日期")
            self.root.after(0, lambda: self.date_combo.config(values=date_texts))
            if date_texts:
                self.root.after(0, lambda: self.date_combo.current(0))

        except Exception as e:
            self.log_message(f"❌ 获取日期列表失败: {str(e)}")

    def get_category_list(self, soup):
        """通过AJAX API获取材料类别列表"""
        try:
            self.log_message("🔄 正在获取材料类别列表...")

            # 通过API获取类别数据，lv=4对应网刊数据
            response = self.session.post(
                CLLB_API_URL,
                data={'lv': '4'},
                timeout=30
            )

            if response.status_code != 200:
                self.log_message(f"⚠️  类别API请求失败，状态码: {response.status_code}")
                return

            # 解析JSON响应
            category_data = response.json()

            self.category_mapping = {}
            # 添加"不限"选项
            self.category_mapping['0'] = '不限'

            for item in category_data:
                code = item.get('code', '').strip()
                name = item.get('name', '').strip()
                if code and name:
                    self.category_mapping[code] = name

            cat_values = list(self.category_mapping.values())
            self.log_message(f"✅ 成功获取 {len(cat_values)} 个类别")
            self.root.after(0, lambda: self.category_combo.config(values=cat_values))
            if cat_values:
                self.root.after(0, lambda: self.category_combo.current(0))

        except Exception as e:
            self.log_message(f"❌ 获取类别列表失败: {str(e)}")

    def query_data(self):
        """查询数据，获取总页数和总记录数（两步查询：先获取jmesa_id_，再用完整参数查询）"""
        def query_task():
            max_retries = 3
            retry_count = 0
            timeout = 60

            while retry_count < max_retries:
                try:
                    retry_count += 1
                    self.log_message(f"🔄 正在查询数据 (第{retry_count}/{max_retries}次尝试)...")

                    selected_city = self.city_var.get()
                    selected_date = self.date_var.get()
                    selected_category = self.category_var.get()

                    if not selected_city or not selected_date or not selected_category:
                        self.log_message("❌ 请选择城市、日期和类别")
                        return

                    # 获取城市ID
                    city_id = None
                    for cid, name in self.city_mapping.items():
                        if name == selected_city:
                            city_id = cid
                            break

                    if not city_id:
                        self.log_message("❌ 未找到选择的城市ID")
                        return

                    # 获取日期code
                    date_code = None
                    for code, name in self.date_list:
                        if name == selected_date:
                            date_code = code
                            break

                    if not date_code:
                        self.log_message("❌ 未找到选择的日期")
                        return

                    # 获取类别code
                    category_code = None
                    for code, name in self.category_mapping.items():
                        if name == selected_category:
                            category_code = code
                            break

                    if category_code is None:
                        self.log_message("❌ 未找到选择的类别")
                        return

                    # 第1步：首次查询获取 jmesa_id_ 和总记录数（使用默认分页15条，让服务器返回完整分页信息）
                    self.log_message("📌 第1步：提交初始查询获取会话ID和总记录数...")
                    form_data = {
                        'searchDateCode': date_code,
                        'searchDateName': selected_date,
                        'searchAreaCode': city_id,
                        'searchAreaName': selected_city,
                        'searchCllvCode': '4',
                        'searchCllbCode': category_code,
                        'searchNumber': '',
                        'searchName': '',
                        'searchModel': '',
                        'maxRows': '15',  # 使用默认值，让服务器返回分页信息
                    }

                    response = self.session.post(SHOW_URL, data=form_data, timeout=timeout)
                    response.encoding = 'utf-8'

                    if response.status_code != 200:
                        self.log_message(f"❌ 第1步查询失败，状态码: {response.status_code}")
                        if retry_count < max_retries:
                            time.sleep(2)
                        continue

                    # 提取 jmesa_id_ 和总记录数
                    soup = BeautifulSoup(response.text, 'html.parser')
                    jmesa_id = None
                    
                    # 从隐藏字段中提取
                    hidden_input = soup.find('input', {'name': 'jmesa_id_'})
                    if hidden_input:
                        jmesa_id = hidden_input.get('value', '').strip()
                    
                    # 或者从脚本中提取
                    if not jmesa_id:
                        scripts = soup.find_all('script')
                        for script in scripts:
                            if script.string and 'jmesa_id_' in script.string:
                                match = re.search(r"jmesa_id_\s*[:=]\s*['\"]([^'\"]+)['\"]", script.string)
                                if match:
                                    jmesa_id = match.group(1)
                                    break

                    if not jmesa_id:
                        self.log_message("❌ 未能获取 jmesa_id_")
                        if retry_count < max_retries:
                            time.sleep(2)
                        continue

                    self.log_message(f"✅ 获取到会话ID: {jmesa_id}")

                    # 从页面脚本中获取真实的总记录数
                    # 查找 jQuery.jmesa.setTotalRowsToLimit('jmesa','2133');
                    total_records = 0
                    scripts = soup.find_all('script')
                    for script in scripts:
                        if script.string and 'setTotalRowsToLimit' in script.string:
                            match = re.search(r"setTotalRowsToLimit\('jmesa','(\d+)'\)", script.string)
                            if match:
                                total_records = int(match.group(1))
                                self.log_message(f"📊 页面显示总记录数: {total_records}")
                                break

                    # 根据总记录数计算需要的页数（每页1000条）
                    import math
                    total_pages = math.ceil(total_records / 1000) if total_records > 0 else 1

                    self.total_records = total_records
                    self.total_pages = total_pages
                    self.jmesa_id = jmesa_id  # 保存jmesa_id供提取使用

                    # 保存调试HTML
                    debug_file_path = os.path.join(self.temp_dir, "query_result_debug.html")
                    with open(debug_file_path, "w", encoding="utf-8") as f:
                        f.write(response.text)

                    self.root.after(0, lambda: self.total_records_label.config(text=f"总记录数: {total_records}"))
                    self.root.after(0, lambda: self.total_pages_label.config(text=f"总页数: {total_pages}"))

                    self.log_message(f"✅ 查询成功，共 {total_records} 条记录，{total_pages} 页")

                    self.root.after(0, lambda: self.query_btn.config(state="disabled"))
                    self.root.after(0, lambda: self.extract_btn.config(state="normal"))

                    return

                except requests.exceptions.Timeout:
                    self.log_message(f"⏱️  查询超时 (第{retry_count}/{max_retries}次)")
                    if retry_count < max_retries:
                        time.sleep(2)
                except requests.exceptions.ConnectionError:
                    self.log_message(f"❌ 网络连接错误 (第{retry_count}/{max_retries}次)")
                    if retry_count < max_retries:
                        time.sleep(2)
                except Exception as e:
                    self.log_message(f"❌ 查询失败: {str(e)} (第{retry_count}/{max_retries}次)")
                    if retry_count < max_retries:
                        time.sleep(2)

            self.log_message(f"❌ 查询失败，已重试{max_retries}次")

        thread = threading.Thread(target=query_task)
        thread.daemon = True
        thread.start()

    def extract_data(self):
        """提取数据"""
        def extract_task():
            try:
                self.log_message("🔄 正在提取数据...")

                selected_city = self.city_var.get()
                selected_date = self.date_var.get()
                selected_category = self.category_var.get()

                if not selected_city or not selected_date or not selected_category:
                    self.log_message("❌ 请选择城市、日期和类别")
                    return

                city_id = None
                for cid, name in self.city_mapping.items():
                    if name == selected_city:
                        city_id = cid
                        break

                if not city_id:
                    self.log_message("❌ 未找到选择的城市ID")
                    return

                date_code = None
                for code, name in self.date_list:
                    if name == selected_date:
                        date_code = code
                        break

                if not date_code:
                    self.log_message("❌ 未找到选择的日期")
                    return

                category_code = None
                for code, name in self.category_mapping.items():
                    if name == selected_category:
                        category_code = code
                        break

                if category_code is None:
                    self.log_message("❌ 未找到选择的类别")
                    return

                pages_to_extract = self.total_pages
                if not self.extract_all_pages_var.get():
                    pages_to_extract = 1

                self.log_message(f"📌 开始提取 {pages_to_extract} 页数据")

                all_data = []
                headers = []

                for page_no in range(1, pages_to_extract + 1):
                    progress = (page_no - 1) / pages_to_extract * 100
                    self.root.after(0, lambda p=progress: self.progress_var.set(p))

                    page_data, page_headers = self.extract_page_data(
                        city_id, date_code, selected_date, selected_city,
                        category_code, page_no
                    )

                    if not page_data:
                        self.log_message(f"️  第 {page_no} 页数据提取失败")
                        continue

                    if not headers:
                        headers = page_headers

                    all_data.extend(page_data)
                    self.log_message(f"✅ 第 {page_no} 页数据提取成功，共 {len(page_data)} 条记录")

                self.all_data = all_data
                self.headers = headers

                self.root.after(0, lambda: self.progress_var.set(100))
                self.log_message(f"🎉 数据提取完成，共提取 {len(all_data)} 条记录")

                self.root.after(0, lambda: self.export_btn.config(state="normal"))

            except Exception as e:
                self.log_message(f"❌ 数据提取失败: {str(e)}")
                self.root.after(0, lambda: self.progress_var.set(0))

        thread = threading.Thread(target=extract_task)
        thread.daemon = True
        thread.start()

    def extract_page_data(self, city_id, date_code, date_name, city_name, category_code, page_no):
        """提取单页数据（使用jmesa分页参数）"""
        max_retries = 3
        retry_count = 0
        timeout = 60

        while retry_count < max_retries:
            try:
                retry_count += 1

                # 构建POST表单数据（包含jmesa分页参数）
                form_data = {
                    'searchDateCode': date_code,
                    'searchDateName': date_name,
                    'searchAreaCode': city_id,
                    'searchAreaName': city_name,
                    'searchCllvCode': '4',
                    'searchCllbCode': category_code,
                    'searchNumber': '',
                    'searchName': '',
                    'searchModel': '',
                    'maxRows': '1000',
                    'jmesa_id_': self.jmesa_id,
                    'jmesa_tr_': 'true',
                    'jmesa_p_': str(page_no),
                    'jmesa_mr_': '1000',
                }

                response = self.session.post(SHOW_URL, data=form_data, timeout=timeout)
                response.encoding = 'utf-8'

                if response.status_code != 200:
                    if retry_count < max_retries:
                        time.sleep(2)
                    continue

                soup = BeautifulSoup(response.text, 'html.parser')

                # 查找数据表格
                data_table = soup.find('table', {'id': 'jmesa'})
                if not data_table:
                    if retry_count < max_retries:
                        time.sleep(2)
                    continue

                # 提取表头
                header_row = data_table.find('tr', class_='header')
                headers = []
                if header_row:
                    header_cells = header_row.find_all(['th', 'td'])
                    for cell in header_cells:
                        text = cell.get_text(strip=True)
                        if text:
                            headers.append(text)

                if not headers:
                    headers = ['材料号', '材料名称', '规格型号', '计量单位', '单价（元）', '备注', '地区', '发布日期', '材料类别']

                # 提取数据行
                data = []
                rows = data_table.find_all('tr')
                for row in rows:
                    if row.get('class') and 'header' in row.get('class'):
                        continue
                    cells = row.find_all('td')
                    if not cells:
                        continue
                    row_data = []
                    for cell in cells:
                        text = cell.get_text(strip=True)
                        text = re.sub(r'\s+', ' ', text).strip()
                        row_data.append(text)

                    while len(row_data) < len(headers):
                        row_data.append('')

                    data.append(row_data[:len(headers)])

                return data, headers

            except requests.exceptions.Timeout:
                if retry_count < max_retries:
                    time.sleep(2)
            except requests.exceptions.ConnectionError:
                if retry_count < max_retries:
                    time.sleep(2)
            except Exception as e:
                if retry_count < max_retries:
                    time.sleep(2)

        return [], []

    def export_data(self):
        """保存数据到Excel/CSV"""
        if not self.all_data or not self.headers:
            messagebox.showwarning("警告", "没有数据可以保存！")
            return

        try:
            clean_data = []
            for row in self.all_data:
                clean_row = []
                for cell in row:
                    if isinstance(cell, str):
                        cell = cell.encode('utf-8', errors='replace').decode('utf-8')
                    clean_row.append(cell)
                clean_data.append(clean_row)

            clean_headers = []
            for header in self.headers:
                if isinstance(header, str):
                    header = header.encode('utf-8', errors='replace').decode('utf-8')
                clean_headers.append(header)

            df = pd.DataFrame(clean_data, columns=clean_headers)

            selected_city = self.city_var.get()
            selected_date = self.date_var.get()

            default_filename = f"辽宁省{selected_city}{selected_date}网刊"

            file_path = filedialog.asksaveasfilename(
                initialfile=default_filename,
                defaultextension=".xlsx",
                filetypes=[("Excel文件", "*.xlsx"), ("CSV文件", "*.csv"), ("所有文件", "*.*")],
                title="保存数据文件"
            )

            if not file_path:
                return

            if file_path.endswith('.xlsx'):
                try:
                    with pd.ExcelWriter(file_path, engine='openpyxl') as writer:
                        df.to_excel(writer, index=False, sheet_name='材料价格')
                        worksheet = writer.sheets['材料价格']

                        from openpyxl.styles import Font, PatternFill, Border, Side, Alignment

                        header_font = Font(bold=True, color="FFFFFF", size=10)
                        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
                        header_alignment = Alignment(horizontal="center", vertical="center")

                        data_font = Font(size=10)
                        data_alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)

                        thin_border = Border(
                            left=Side(style='thin'), right=Side(style='thin'),
                            top=Side(style='thin'), bottom=Side(style='thin')
                        )

                        for col_num, header in enumerate(clean_headers, 1):
                            cell = worksheet.cell(row=1, column=col_num)
                            cell.font = header_font
                            cell.fill = header_fill
                            cell.alignment = header_alignment
                            cell.border = thin_border

                        for row_num in range(2, len(df) + 2):
                            for col_num in range(1, len(clean_headers) + 1):
                                cell = worksheet.cell(row=row_num, column=col_num)
                                cell.font = data_font
                                cell.alignment = data_alignment
                                cell.border = thin_border

                        for column in worksheet.columns:
                            max_length = 0
                            column_letter = column[0].column_letter
                            for cell in column:
                                try:
                                    if len(str(cell.value)) > max_length:
                                        max_length = len(str(cell.value))
                                except:
                                    pass
                            adjusted_width = min(max_length + 2, 100)
                            worksheet.column_dimensions[column_letter].width = adjusted_width

                        worksheet.row_dimensions[1].height = 21
                        for row_num in range(2, len(df) + 2):
                            worksheet.row_dimensions[row_num].height = 21

                        even_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
                        for row_num in range(2, len(df) + 2, 2):
                            for col_num in range(1, len(clean_headers) + 1):
                                cell = worksheet.cell(row=row_num, column=col_num)
                                cell.fill = even_fill

                    self.log_message(f"✅ Excel数据已保存到: {file_path}")
                except Exception as e:
                    csv_path = file_path.replace('.xlsx', '.csv')
                    df.to_csv(csv_path, index=False, encoding='utf-8-sig')
                    self.log_message(f"🔄 无法保存为Excel，已保存为CSV: {csv_path}")
                    file_path = csv_path
            elif file_path.endswith('.csv'):
                df.to_csv(file_path, index=False, encoding='utf-8-sig', sep=',')
                self.log_message(f"✅ CSV数据已保存到: {file_path}")
            else:
                excel_path = file_path + '.xlsx'
                with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
                    df.to_excel(writer, index=False, sheet_name='材料价格')
                self.log_message(f"✅ Excel数据已保存到: {excel_path}")
                file_path = excel_path

            messagebox.showinfo("成功", f"数据已成功保存！\n文件路径: {file_path}\n记录数: {len(self.all_data)}")

        except Exception as e:
            self.log_message(f"❌ 保存数据时出错：{str(e)}")
            messagebox.showerror("错误", f"保存失败: {str(e)}")


if __name__ == "__main__":
    root = ttk.Window(themename="cosmo")
    app = MaterialPriceScraper(root)
    root.mainloop()
