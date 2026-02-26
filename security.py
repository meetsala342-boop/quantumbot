import os, sys, hmac, hashlib, logging, platform, subprocess, threading, time, json
from cryptography.fernet import Fernet

log = logging.getLogger("QuantumBot.Security")

class CredentialVault:
    def __init__(self, vault_path="vault.enc", key_path="vault.key"):
        self.vault_path = vault_path
        self.key_path = key_path
    def generate_key(self):
        key = Fernet.generate_key()
        with open(self.key_path, "wb") as f: f.write(key)
        log.info("Vault key generated.")
        return key
    def save_credentials(self, credentials):
        if not os.path.exists(self.key_path): self.generate_key()
        with open(self.key_path, "rb") as f: key = f.read()
        fernet = Fernet(key)
        encrypted = fernet.encrypt(json.dumps(credentials).encode())
        with open(self.vault_path, "wb") as f: f.write(encrypted)
        log.info("Credentials encrypted and saved.")
    def load_credentials(self):
        try:
            with open(self.key_path, "rb") as f: key = f.read()
            with open(self.vault_path, "rb") as f: encrypted = f.read()
            return json.loads(Fernet(key).decrypt(encrypted).decode())
        except FileNotFoundError: return {}
        except Exception as e: log.critical("SECURITY ALERT: Vault error -> " + str(e)); return {}

class TradeGuard:
    def __init__(self, secret_key="quantum_bot_secret_2026"):
        self.secret_key = secret_key.encode()
    def sign_trade(self, trade):
        payload = json.dumps(trade, sort_keys=True).encode()
        return hmac.new(self.secret_key, payload, hashlib.sha256).hexdigest()
    def verify_trade(self, trade, signature):
        valid = hmac.compare_digest(self.sign_trade(trade), signature)
        if not valid: log.critical("SECURITY ALERT: Trade tampering detected!")
        return valid
    def validate_trade_limits(self, trade, max_qty=500, max_value=1000000):
        qty = trade.get("quantity", 0); price = trade.get("price", 0); value = qty * price
        if qty > max_qty: log.critical(f"SECURITY ALERT: Qty {qty} exceeds max {max_qty}!"); return False
        if value > max_value: log.critical(f"SECURITY ALERT: Value {value} exceeds max {max_value}!"); return False
        return True

class EnvironmentGuard:
    SUSPICIOUS = ["wireshark","fiddler","charles","mitmproxy","processhacker","x64dbg","ollydbg","ida"]
    def check_environment(self):
        checks = [self._check_debugger(), self._check_processes(), self._check_integrity()]
        if all(checks): log.info("Security check: ALL CLEAR")
        else: log.critical("SECURITY ALERT: Integrity check FAILED!")
        return all(checks)
    def _check_debugger(self):
        if sys.gettrace() is not None: log.warning("SECURITY ALERT: Debugger detected!"); return False
        return True
    def _check_processes(self):
        try:
            result = subprocess.check_output("tasklist" if platform.system()=="Windows" else "ps aux", shell=True, stderr=subprocess.DEVNULL).decode(errors="ignore").lower()
            for p in self.SUSPICIOUS:
                if p in result: log.critical(f"SECURITY ALERT: Suspicious process: {p}"); return False
        except: pass
        return True
    def _check_integrity(self):
        files = ["main.py","security.py"]; hfile = "file_hashes.json"
        curr = {f: hashlib.sha256(open(f,"rb").read()).hexdigest() for f in files if os.path.exists(f)}
        if not os.path.exists(hfile):
            with open(hfile,"w") as f: json.dump(curr, f)
            log.info("File integrity baseline created."); return True
        saved = json.load(open(hfile))
        for f,h in curr.items():
            if f in saved and saved[f] != h: log.critical(f"SECURITY ALERT: {f} was MODIFIED!"); return False
        return True

class SecurityMonitor:
    def __init__(self, check_interval=60):
        self.check_interval = check_interval
        self.env_guard = EnvironmentGuard()
        self._running = False
    def start(self):
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()
        log.info("Security monitor started.")
    def stop(self): self._running = False
    def _loop(self):
        while self._running: self.env_guard.check_environment(); time.sleep(self.check_interval)

def initialize_security():
    log.info("Initializing security...")
    EnvironmentGuard().check_environment()
    m = SecurityMonitor(60); m.start()
    log.info("Security ready.")
    return m
