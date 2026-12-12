"""相容舊入口：V2 主程式已移到 monitor.py，這裡只轉呼叫。

舊 workflow 若還在跑 python asia_monitor.py，也會跑到 V2，不會重複舊邏輯。
"""
from monitor import run

if __name__ == "__main__":
    run()
