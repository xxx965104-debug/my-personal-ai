import os
import json
import base64
import hashlib
import urllib.parse
import re
import requests
import flet as ft

KEY_FILE = "secret.key"
MEMORY_FILE = "chat_memory.enc"
CONFIG_FILE = "config.enc"

def get_cipher_key():
    if not os.path.exists(KEY_FILE):
        raw_key = os.urandom(32)
        with open(KEY_FILE, "wb") as f:
            f.write(raw_key)
        return raw_key
    with open(KEY_FILE, "rb") as f:
        return f.read()

def encrypt_data(plain_text):
    key = get_cipher_key()
    data = plain_text.encode("utf-8")
    encrypted = bytearray()
    for i in range(len(data)):
        key_stream = hashlib.sha256(key + i.to_bytes(4, "big")).digest()[0]
        encrypted.append(data[i] ^ key_stream)
    return base64.b64encode(bytes(encrypted)).decode("utf-8")

def decrypt_data(cipher_text):
    key = get_cipher_key()
    data = base64.b64decode(cipher_text.encode("utf-8"))
    decrypted = bytearray()
    for i in range(len(data)):
        key_stream = hashlib.sha256(key + i.to_bytes(4, "big")).digest()[0]
        decrypted.append(data[i] ^ key_stream)
    return bytes(decrypted).decode("utf-8")

def load_api_key():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return decrypt_data(f.read())
    return ""

def save_api_key(api_key):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write(encrypt_data(api_key.strip()))

def load_memory():
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                return json.loads(decrypt_data(f.read()))
        except Exception:
            return []
    return []

def save_memory(history):
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        f.write(encrypt_data(json.dumps(history[-30:], ensure_ascii=False)))

def secure_web_search(search_query):
    web_content = ""
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36"}
    try:
        encoded_q = urllib.parse.quote_plus(search_query)
        ddg_url = "https://html.duckduckgo" + f".com/html/?q={encoded_q}"
        res = requests.get(ddg_url, headers=headers, timeout=10)
        snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', res.text, re.S)
        titles = re.findall(r'<a class="result__a"[^>]*>(.*?)</a>', res.text, re.S)
        for idx in range(min(3, len(snippets))):
            clean_title = re.sub(r"<[^>]+>", "", titles[idx]).strip() if idx < len(titles) else "Web"
            clean_snip = re.sub(r"<[^>]+>", "", snippets[idx]).strip()
            web_content += f"\n[সোর্স {idx+1}: {clean_title}]\n{clean_snip}\n"
    except Exception:
        pass
    return web_content

def call_groq(api_key, messages, temp=0.3):
    base = "https://api.groq" + ".com/openai/v1"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    models_res = requests.get(base + "/models", headers=headers, timeout=15).json()
    active_model = models_res["data"][0]["id"]
    for m in models_res.get("data", []):
        if "llama" in m["id"].lower() or "gpt" in m["id"].lower():
            active_model = m["id"]
            break
    payload = {"model": active_model, "messages": messages, "temperature": temp}
    res = requests.post(base + "/chat/completions", headers=headers, json=payload, timeout=30)
    res.raise_for_status()
    return res.json()["choices"][0]["message"]["content"]

def main(page: ft.Page):
    page.title = "My Personal AI"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0f172a"
    page.padding = 12

    chat_list = ft.ListView(expand=True, spacing=10, auto_scroll=True)
    status_text = ft.Text("", size=12, color="#38bdf8", italic=True)

    def add_bubble(text, is_user):
        chat_list.controls.append(
            ft.Row(
                [
                    ft.Container(
                        content=ft.Text(text, color="white", size=14, selectable=True),
                        bgcolor="#2563eb" if is_user else "#1e293b",
                        padding=12,
                        border_radius=14,
                        width=280,
                    )
                ],
                alignment=ft.MainAxisAlignment.END if is_user else ft.MainAxisAlignment.START,
            )
        )
        page.update()

    def clear_chat(e):
        if os.path.exists(MEMORY_FILE):
            os.remove(MEMORY_FILE)
        chat_list.controls.clear()
        add_bubble("🧹 মেমোরি মুছে ফেলা হয়েছে! নতুন করে প্রশ্ন করো।", False)

    def open_key_dialog(e=None):
        key_input = ft.TextField(label="Groq API Key (gsk_...)", value=load_api_key(), password=True)
        def save_k(ev):
            save_api_key(key_input.value)
            dlg.open = False
            page.update()
        dlg = ft.AlertDialog(
            title=ft.Text("🔐 API Key সেটআপ"),
            content=key_input,
            actions=[ft.TextButton("সেভ করো", on_click=save_k)],
        )
        page.overlay.append(dlg)
        dlg.open = True
        page.update()

    page.appbar = ft.AppBar(
        title=ft.Text("🛡️ পার্সোনাল AI", weight=ft.FontWeight.BOLD, color="#38bdf8"),
        bgcolor="#1e293b",
        actions=[
            ft.IconButton(ft.Icons.KEY, on_click=open_key_dialog, tooltip="API Key"),
            ft.IconButton(ft.Icons.DELETE_OUTLINE, on_click=clear_chat, tooltip="Clear Memory"),
        ],
    )

    history = load_memory()
    if not history:
        add_bubble("হ্যালো! আমি তোমার পার্সোনাল AI অ্যাপ। উপরে চাবি (🔑) আইকনে API Key সেভ করে প্রশ্ন করো!", False)
    else:
        for m in history:
            add_bubble(m["content"], m["role"] == "user")

    msg_box = ft.TextField(hint_text="এখানে প্রশ্ন লেখো...", expand=True, border_radius=20)

    def send_click(e):
        user_q = msg_box.value.strip()
        api_key = load_api_key()
        if not user_q:
            return
        if not api_key:
            open_key_dialog()
            return

        msg_box.value = ""
        add_bubble(user_q, True)
        status_text.value = "🧠 উদ্দেশ্য বিশ্লেষণ ও ইন্টারনেট যাচাই চলছে..."
        page.update()

        try:
            hist = load_memory()
            recent = "\n".join([f"{m['role']}: {m['content']}" for m in hist[-4:]])
            intent_p = f"আগের কথা: {recent}\nপ্রশ্ন: '{user_q}'\nইন্টারনেটে লেটেস্ট তথ্য খুঁজতে হলে ১টি ইংরেজি সার্চ কুয়েরি লেখো, না হলে NO_SEARCH লেখো।"
            decision = call_groq(api_key, [{"role": "user", "content": intent_p}], temp=0.1).strip()

            web_info = ""
            if decision != "NO_SEARCH":
                status_text.value = f"🌐 ইন্টারনেটে খোঁজা হচ্ছে: {decision}..."
                page.update()
                web_info = secure_web_search(decision)

            sys_p = "তুমি একজন বিচক্ষণ বাংলা AI সহকারী। আগের কথা মনে রেখে, ইন্টারনেটের তথ্য যাচাই করে সঠিক উত্তর ও শেষে নিজের যৌক্তিক মতামত দাও।"
            final_u = f"প্রশ্ন: {user_q}" + (f"\n\nইন্টারনেট তথ্য:\n{web_info}" if web_info else "")
            msgs = [{"role": "system", "content": sys_p}] + hist[-10:] + [{"role": "user", "content": final_u}]

            reply = call_groq(api_key, msgs, temp=0.3)
            add_bubble(reply, False)

            hist.append({"role": "user", "content": user_q})
            hist.append({"role": "assistant", "content": reply})
            save_memory(hist)
        except Exception as ex:
            add_bubble(f"❌ এরর: {ex}", False)

        status_text.value = ""
        page.update()

    page.add(
        chat_list,
        status_text,
        ft.Row([msg_box, ft.IconButton(ft.Icons.SEND, icon_color="#38bdf8", on_click=send_click)]),
    )

ft.app(main)
