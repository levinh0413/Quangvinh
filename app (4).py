import sys
import os
import time
import json
import re
import threading
import hashlib
import ssl
import gc
from concurrent.futures import ThreadPoolExecutor

from curl_cffi import requests as curl_requests
import paho.mqtt.client as mqtt

# Định nghĩa các biến cấu hình hệ thống
DEFAULT_MIN_DELAY = 3.0
MAX_THREADS_CAP = 20

# Khởi tạo hệ màu ANSI cho Terminal (Giao diện cầu vồng Quang Vinh)
R = "\033[91m"
G = "\033[92m"
C = "\033[96m"
Y = "\033[93m"
M = "\033[95m"
RESET = "\033[0m"
COLORS = [R, Y, G, C, M]

try:
    from colorama import init as colorama_init, Fore, Style
    colorama_init(autoreset=True)
    BLUE = Fore.BLUE + Style.BRIGHT
    RESET_COLORAMA = Style.RESET_ALL
except Exception:
    if os.name == 'nt':
        os.system('')
    BLUE = "\033[94m\033[1m"
    RESET_COLORAMA = "\033[0m"

def cprint(*args, **kwargs):
    sep = kwargs.pop('sep', ' ')
    end = kwargs.pop('end', '\n')
    text = sep.join(str(a) for a in args)
    sys.stdout.write(f"{C}{text}{RESET}{end}")
    sys.stdout.flush()

def rainbow(text):
    return "".join(
        COLORS[i % len(COLORS)] + char
        for i, char in enumerate(text)
    ) + RESET

def print_banner():
    if os.name == 'nt':
        os.system('cls')
    else:
        os.system('clear')
        
    print(R + "╔" + "═" * 58 + "╗")
    print(rainbow("║"))
    print(rainbow("║       ██████╗ ██╗   ██╗ █████╗ ███╗   ██╗ ██████╗"))
    print(rainbow("║      ██╔═══██╗██║   ██║██╔══██╗████╗  ██║██╔════╝"))
    print(rainbow("║      ██║   ██║██║   ██║███████║██╔██╗ ██║██║"))
    print(rainbow("║      ██║   ██║╚██╗ ██╔╝██╔══██║██║╚██╗██║██║"))
    print(rainbow("║      ╚██████╔╝ ╚████╔╝ ██║  ██║██║ ╚████║╚██████╗"))
    print(rainbow("║       ╚═════╝   ╚═══╝  ╚═╝  ╚═╝╚═╝  ╚═══╝ ╚═════╝"))
    print(rainbow("║"))
    print(R + "║" + RESET + C + "              QUANG VINH TREO MESS" + R + "              ║")
    print(R + "╚" + "═" * 58 + "╝" + RESET)

def fb_extract_user_id(cookie):
    try:
        return re.search(r"c_user=(\d+)", cookie).group(1)
    except Exception:
        return None

def fb_init_ck(cookie):
    user_id = fb_extract_user_id(cookie)
    if not user_id:
        return None
    session = curl_requests.Session(impersonate="chrome")
    headers = {
        'Cookie': cookie,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'vi-VN,vi;q=0.9,en;q=0.8',
    }
    session.headers.update(headers)
    try:
        response = session.get('https://www.facebook.com/', timeout=30)
        fb_dtsg = None
        for pattern in [
            r'"token":"([^"]+)"',
            r'name="fb_dtsg" value="([^"]+)"',
            r'"DTSGInitData",\[\],\{"token":"([^"]+)"',
        ]:
            match = re.search(pattern, response.text)
            if match:
                fb_dtsg = match.group(1)
                break
        if not fb_dtsg:
            response = session.get('https://mbasic.facebook.com/', timeout=30)
            match = re.search(r'name="fb_dtsg" value="([^"]+)"', response.text)
            if match:
                fb_dtsg = match.group(1)
        if not fb_dtsg:
            return None
        return {'user_id': user_id, 'fb_dtsg': fb_dtsg, 'cookie': cookie, 'session': session}
    except Exception:
        return None

def fb_generate_offline_threading_id():
    return str(int(time.time() * 1000))

def fb_generate_session_id():
    return str(int(time.time() * 1000))

def fb_generate_client_id():
    return hashlib.md5(str(time.time()).encode()).hexdigest()[:16]

def fb_json_minimal(obj):
    return json.dumps(obj, separators=(',', ':'))

def fb_get_thread_list(cookie, limit=50):
    params = fb_init_ck(cookie)
    if not params:
        return None
    try:
        variables = {
            "includeDeliveryReceipts": True,
            "includeSeqID": False,
            "includeThreadInfos": True,
            "limit": limit,
            "tags": ["INBOX"]
        }
        data = {
            'fb_dtsg': params['fb_dtsg'],
            'variables': json.dumps(variables),
            'doc_id': '1349387578499440'
        }
        response = params['session'].post('https://www.facebook.com/api/graphql/', data=data, timeout=30)
        if response.status_code != 200:
            return None
        result = response.json()
        threads = []
        if 'data' in result and 'viewer' in result['data']:
            edges = result['data']['viewer']['message_threads'].get('edges', [])
            for edge in edges:
                node = edge.get('node', {})
                tid = node.get('thread_key', {}).get('thread_fbid') or node.get('thread_key', {}).get('other_user_id')
                if not tid:
                    tid = node.get('id', '').split('.')[-1] if node.get('id') else None
                if not tid:
                    continue
                name = node.get('name') or node.get('thread_key', {}).get('other_user_id') or f"Box_{tid}"
                threads.append({'id': str(tid), 'name': name})
        return threads if threads else None
    except Exception as e:
        cprint(f"[Lỗi lấy danh sách box]: {e}")
        return None

def fb_choose_boxes_from_list(threads):
    cprint("\n" + "=" * 60)
    cprint("  DANH SÁCH BOX CHAT:")
    cprint("=" * 60)
    for i, t in enumerate(threads, 1):
        name = t['name']
        if len(name) > 40:
            name = name[:37] + "..."
        cprint(f"  {i:3d}. [{t['id']}] {name}")
    cprint("=" * 60)
    cprint("Nhập số thứ tự (cách nhau bởi dấu phẩy), hoặc 'all' để chọn tất cả.")
    while True:
        try:
            raw = input(C + "Chọn box: " + RESET).strip().lower()
            if not raw:
                continue
            if raw == 'all':
                return [t['id'] for t in threads]
            parts = [p.strip() for p in raw.split(',') if p.strip()]
            idxs = [int(p) for p in parts]
            if all(1 <= i <= len(threads) for i in idxs):
                return [threads[i - 1]['id'] for i in idxs]
            print(R + f"[!] Vui lòng nhập số từ 1 đến {len(threads)}!" + RESET)
        except (KeyboardInterrupt, EOFError):
            sys.exit(0)
        except Exception:
            print(R + "[!] Nhập không hợp lệ! Ví dụ: 1,3,5 hoặc 'all'" + RESET)

fb_mqtt_lock = threading.Lock()

def fb__run_treo(mqtt_client, thread_id, text, user_id, ws_req_number, ws_task_number):
    ws_req_number += 1
    ws_task_number += 1
    content = {
        "app_id": "2220391788200892",
        "payload": {"data_trace_id": None, "epoch_id": int(fb_generate_offline_threading_id()), "tasks": [],
                    "version_id": "7545284305482586"},
        "request_id": ws_req_number, "type": 3,
    }
    task_payload = {"initiating_source": 0, "multitab_env": 0, "otid": fb_generate_offline_threading_id(),
                    "send_type": 1, "skip_url_preview_gen": 0, "source": 0, "sync_group": 1, "text": text,
                    "text_has_links": 0, "thread_id": int(thread_id)}
    task = {"failure_count": None, "label": "46", "payload": json.dumps(task_payload), "queue_name": str(thread_id),
            "task_id": ws_task_number}
    content["payload"]["tasks"].append(task)
    ws_task_number += 1
    task_mark_payload = {"last_read_watermark_ts": int(time.time() * 1000), "sync_group": 1, "thread_id": int(thread_id)}
    task_mark = {"failure_count": None, "label": "21", "payload": json.dumps(task_mark_payload),
                 "queue_name": str(thread_id), "task_id": ws_task_number}
    content["payload"]["tasks"].append(task_mark)
    content["payload"] = json.dumps(content["payload"])
    try:
        with fb_mqtt_lock:
            mqtt_client.publish("/ls_req", json.dumps(content), qos=1, retain=False)
        return True, ws_req_number, ws_task_number
    except Exception as e:
        cprint(f"[Lỗi publish MQTT]: {e}")
        return False, ws_req_number, ws_task_number

def fb_on_connect_mqtt(client, userdata, flags, rc):
    if rc == 0:
        client.subscribe([("/t_ms", 0)])
        queue = {"sync_api_version": 10, "max_deltas_able_to_process": 1000, "delta_batch_size": 500,
                 "encoding": "JSON", "entity_fbid": userdata['user_id'],
                 "initial_titan_sequence_id": userdata['last_seq_id'], "device_params": None}
        client.publish("/messenger_sync_create_queue", fb_json_minimal(queue), qos=1, retain=False)

def fb_on_disconnect_mqtt(client, userdata, rc):
    if rc != 0:
        try:
            time.sleep(5)
            client.reconnect()
        except Exception as e:
            cprint(f"[Lỗi reconnect MQTT]: {e}")

def fb_connect_mqtt(cookie, user_id, last_seq_id, session_id):
    chat_on = fb_json_minimal(True)
    user = {"u": user_id, "s": session_id, "chat_on": chat_on, "fg": False, "d": fb_generate_client_id(),
            "ct": "websocket", "aid": 219994525426954,
            "st": ["/t_ms", "/messenger_sync_get_diffs", "/messenger_sync_create_queue"]}
    mqtt_client = mqtt.Client(client_id="mqttwsclient", clean_session=True, protocol=mqtt.MQTTv31,
                              transport="websockets", userdata={'user_id': user_id, 'last_seq_id': last_seq_id})
    try:
        mqtt_client.tls_set(certfile=None, keyfile=None, cert_reqs=ssl.CERT_NONE, tls_version=ssl.PROTOCOL_TLSv1_2)
    except Exception:
        pass
    mqtt_client.on_connect = fb_on_connect_mqtt
    mqtt_client.on_disconnect = fb_on_disconnect_mqtt
    mqtt_client.username_pw_set(username=fb_json_minimal(user))
    mqtt_client.ws_set_options(
        path="/chat?region=eag&sid=" + session_id,
        headers={"Cookie": cookie, "Origin": "https://www.messenger.com", "User-Agent": "Mozilla/5.0",
                 "Referer": "https://www.messenger.com/", "Host": "edge-chat.messenger.com"},
    )
    try:
        mqtt_client.connect("edge-chat.messenger.com", 443, 60)
        mqtt_client.loop_start()
        return mqtt_client
    except Exception as e:
        cprint(f"[Lỗi kết nối MQTT]: {e}")
        return None

if __name__ == "__main__":
    print_banner()
    cprint("==========================================================")
    cprint("            HƯỚNG DẪN CÁC BƯỚC THỰC HIỆN TREO MESS")
    cprint("==========================================================")
    cprint(" Bước 1: Nhập Cookie tài khoản Facebook của bạn.")
    cprint(" Bước 2: Chọn box chat từ danh sách hoặc nhập ID thủ công.")
    cprint(" Bước 3: Nhập nội dung tin nhắn cần treo spam.")
    cprint(" Bước 4: Nhập thời gian delay giữa các lần gửi (giây).")
    cprint("==========================================================")
    
    # BƯỚC 1: Nhập Cookie
    try:
        cookie = input(C + "\n[BƯỚC 1] Nhập Cookie Facebook của bạn: " + RESET).strip()
    except Exception:
        cookie = ""
        
    if not cookie:
        cprint("[!] Lỗi: Cookie không được để trống!")
        sys.exit(1)
        
    user_id = fb_extract_user_id(cookie)
    if not user_id:
        cprint("[!] Lỗi: Cookie Facebook không hợp lệ!")
        sys.exit(1)
        
    cprint(f"[+] Đã nhận diện User ID: {user_id}")
    
    cprint("[*] Đang tải danh sách box chat từ tài khoản của bạn...")
    threads = fb_get_thread_list(cookie)
    
    selected_boxes = []
    if threads:
        cprint(f"[+] Đã tải thành công {len(threads)} box chat.")
        # BƯỚC 2: Chọn box / ID nhóm
        choice_type = input(C + "\n[BƯỚC 2] Bạn muốn (1) Chọn từ danh sách hay (2) Nhập ID thủ công? Nhập 1 hoặc 2: " + RESET).strip()
        if choice_type == '2':
            manual_input = input(C + "Nhập ID các box (cách nhau bởi dấu phẩy): " + RESET).strip()
            selected_boxes = [b.strip() for b in manual_input.split(',') if b.strip()]
        else:
            selected_boxes = fb_choose_boxes_from_list(threads)
    else:
        cprint("[!] Không thể lấy danh sách tự động. Chuyển sang chế độ nhập ID thủ công.")
        manual_input = input(C + "\n[BƯỚC 2] Nhập ID box cần treo (cách nhau bởi dấu phẩy): " + RESET).strip()
        selected_boxes = [b.strip() for b in manual_input.split(',') if b.strip()]

    if not selected_boxes:
        cprint("[!] Chưa chọn box nào để treo. Dừng chương trình.")
        sys.exit(1)

    cprint(f"[+] Tổng số box được chọn để treo: {len(selected_boxes)}")

    # BƯỚC 3: Nhập nội dung tin nhắn
    text_treo = input(C + "\n[BƯỚC 3] Nhập nội dung tin nhắn cần treo: " + RESET).strip()
    if not text_treo:
        text_treo = "Quang Vinh Treo Mess"
        cprint(f"[*] Sử dụng nội dung mặc định: {text_treo}")

    # BƯỚC 4: Nhập thời gian delay
    try:
        delay_input = input(C + f"\n[BƯỚC 4] Nhập thời gian delay (giây, mặc định {DEFAULT_MIN_DELAY}): " + RESET).strip()
        delay_treo = float(delay_input) if delay_input else DEFAULT_MIN_DELAY
    except ValueError:
        delay_treo = DEFAULT_MIN_DELAY
        cprint(f"[*] Giá trị không hợp lệ, dùng delay mặc định: {delay_treo}s")

    cprint(f"\n[*] Đang khởi tạo kết nối MQTT...")
    session_id = fb_generate_session_id()
    client = fb_connect_mqtt(cookie, user_id, 0, session_id)
    
    if client:
        cprint(f"[+] Kết nối MQTT thành công! Bắt đầu tiến trình treo tự động...")
        req_num = 0
        task_num = 0
        success_count = 0  # Biến đếm số tin nhắn đã gửi thành công
        try:
            while True:
                for box_id in selected_boxes:
                    status, req_num, task_num = fb__run_treo(client, box_id, text_treo, user_id, req_num, task_num)
                    if status:
                        success_count += 1
                        msg_log = f"[Đã spam thành công] | Box ID: {box_id} | Tổng tin đã gửi: {success_count}"
                        print(rainbow(msg_log))
                    time.sleep(delay_treo / max(1, len(selected_boxes)))
        except KeyboardInterrupt:
            cprint("[!] Đã dừng chương trình bởi người dùng.")
    else:
        cprint("[!] Không thể kết nối MQTT. Vui lòng kiểm tra lại Cookie.")
        