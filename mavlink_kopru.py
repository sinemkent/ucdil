"""
Uçuş köprüsü: MAVLink mesaj tanımlarını pymavlink ile ArduPilot SITL'e gönderir.

SITL başlatma (ayrı terminalde):
    sim_vehicle.py -v ArduCopter --console --map --out=udp:127.0.0.1:14551

GÜVENLİK: Motorlar sesle çalıştırılmaz. Kalkıştan önce pilot, MAVProxy
konsolunda "mode guided" ve "arm throttle" komutlarını kendisi verir.
(--sitl-arm bayrağı yalnızca simülatörde deneme kolaylığı içindir.)
"""
import math
import time

try:
    from pymavlink import mavutil
except ImportError:  # köprü olmadan da proje çalışsın
    mavutil = None


class Kopru:
    def __init__(self, adres="udp:127.0.0.1:14551", sitl_arm=False, kayit=print):
        if mavutil is None:
            raise RuntimeError("pymavlink kurulu değil: pip install pymavlink")
        self.kayit = kayit
        self.bag = mavutil.mavlink_connection(adres)
        self.kayit(f"[köprü] {adres} bekleniyor...")
        self.bag.wait_heartbeat(timeout=30)
        self.kayit(f"[köprü] bağlandı: sistem {self.bag.target_system}")
        self.sitl_arm = sitl_arm

    # ---------------------------------------------------------------- yardımcı
    def _komut_long(self, cmd_id, p1=0, p2=0, p3=0, p4=0, p5=0, p6=0, p7=0):
        self.bag.mav.command_long_send(self.bag.target_system, self.bag.target_component,
                                       cmd_id, 0, p1, p2, p3, p4, p5, p6, p7)
        ack = self.bag.recv_match(type="COMMAND_ACK", blocking=True, timeout=3)
        if ack and ack.result != 0:
            raise RuntimeError(f"araç komutu reddetti (cmd={cmd_id}, sonuç={ack.result})")

    def _konum(self):
        m = self.bag.recv_match(type="LOCAL_POSITION_NED", blocking=True, timeout=2)
        return (m.x, m.y, m.z) if m else None

    def _irtifa_bekle(self, hedef, tolerans=0.3, zaman_asimi=30):
        bas = time.time()
        while time.time() - bas < zaman_asimi:
            k = self._konum()
            if k and abs(-k[2] - hedef) < tolerans:
                return
        self.kayit("[köprü] uyarı: hedef irtifaya zamanında ulaşılamadı")

    def _hedef_bekle(self, hedef, tolerans=0.4, zaman_asimi=40):
        bas = time.time()
        while time.time() - bas < zaman_asimi:
            k = self._konum()
            if k and math.dist(k, hedef) < tolerans:
                return
        self.kayit("[köprü] uyarı: hedefe zamanında ulaşılamadı")

    def guided_ve_arm_denetle(self):
        self.bag.set_mode("GUIDED")
        hb = self.bag.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
        armed = bool(hb and hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        if not armed:
            if not self.sitl_arm:
                raise RuntimeError("araç arm edilmemiş. Pilot MAVProxy'de 'arm throttle' vermeli.")
            self.bag.arducopter_arm()
            self.bag.motors_armed_wait()

    # ---------------------------------------------------------------- yürütme
    def gonder(self, m: dict):
        if m is None:
            return
        ad = m.get("komut", m["mesaj"])
        self.kayit(f"[köprü] → {ad} {({k: v for k, v in m.items() if k not in ('mesaj', 'komut', 'id')})}")
        if m["mesaj"] == "SET_POSITION_TARGET_LOCAL_NED":
            once = self._konum()
            self.bag.mav.set_position_target_local_ned_send(
                0, self.bag.target_system, self.bag.target_component, m["frame"], m["type_mask"],
                m["x"], m["y"], m["z"], 0, 0, 0, 0, 0, 0, 0, 0)
            if once:  # gövde ekseni → yerel eksen dönüşümünü araç yapar; yaklaşık bekleme
                time.sleep(0.5)
                mesafe = math.sqrt(m["x"] ** 2 + m["y"] ** 2 + m["z"] ** 2)
                time.sleep(min(30, mesafe / 1.5 + 1))
            return
        if m["komut"] == "MAV_CMD_NAV_TAKEOFF":
            self.guided_ve_arm_denetle()
            self._komut_long(m["id"], p7=m["param7"])
            self._irtifa_bekle(m["param7"])
        elif m["komut"] == "MAV_CMD_NAV_LAND":
            self.bag.set_mode("LAND")
        elif m["komut"] == "MAV_CMD_NAV_RETURN_TO_LAUNCH":
            self.bag.set_mode("RTL")
        elif m["komut"] == "MAV_CMD_NAV_LOITER_UNLIM":
            # Guided kipinde yeni hedef verilmedikçe araç konumunu korur
            if m.get("süre_s"):
                time.sleep(m["süre_s"])
        elif m["komut"] == "MAV_CMD_CONDITION_YAW":
            self._komut_long(m["id"], m["param1"], m["param2"], m["param3"], m["param4"])
            time.sleep(m["param1"] / m["param2"] + 0.5)
        elif m["komut"] == "MAV_CMD_DO_CHANGE_SPEED":
            self._komut_long(m["id"], m["param1"], m["param2"], m["param3"])

    def yurut(self, mesajlar):
        for m in mesajlar:
            self.gonder(m)
