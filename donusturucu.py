"""
Dönüştürücü (converter): UçDil AST → düz komut listesi → JSON → MAVLink mesaj tanımları.

  1) tekrarla bloklarını açar (loop unrolling)
  2) her komutu belgede tanımlanan yapılandırılmış biçime (JSON) çevirir
  3) her JSON komutunu ArduPilot Copter Guided kipinde karşılığı olan
     MAVLink mesajına eşler
"""
import json
from .parser import ayristir, Komut

AZAMI_ACILIM = 50  # tekrarla açıldıktan sonra en fazla bu kadar komut


class DonusturmeHatasi(Exception):
    pass


def ac(komutlar, derinlik=0):
    """tekrarla bloklarını özyinelemeli olarak açar."""
    if derinlik > 3:
        raise DonusturmeHatasi("tekrarla en fazla 3 kat iç içe olabilir")
    duz = []
    for k in komutlar:
        if k.eylem == "tekrarla":
            kez = k.argumanlar["kez"]
            if not isinstance(kez, int) or kez < 1:
                raise DonusturmeHatasi(f"satır {k.satir}: tekrar sayısı pozitif tam sayı olmalı")
            ic = ac(k.govde, derinlik + 1)
            duz.extend(ic * kez)
        else:
            duz.append(k)
        if len(duz) > AZAMI_ACILIM:
            raise DonusturmeHatasi(f"program açıldığında {AZAMI_ACILIM} komutu aşıyor")
    return duz


def json_komut(k: Komut) -> dict:
    return {"eylem": k.eylem, **k.argumanlar}


# ArduPilot / MAVLink sabitleri (pymavlink gerektirmeden belgelemek için sayısal)
MAV_CMD_NAV_TAKEOFF = 22
MAV_CMD_NAV_LAND = 21
MAV_CMD_NAV_RETURN_TO_LAUNCH = 20
MAV_CMD_NAV_LOITER_UNLIM = 17
MAV_CMD_CONDITION_YAW = 115
MAV_CMD_DO_CHANGE_SPEED = 178
MAV_FRAME_BODY_OFFSET_NED = 9
YALNIZ_KONUM_MASKESI = 0b0000_1101_1111_1000  # hız/ivme/yaw yok sayılır

YON_VEKTORU = {"ileri": (1, 0), "geri": (-1, 0), "sağ": (0, 1), "sol": (0, -1)}


def mavlink_mesaji(j: dict) -> dict | None:
    """JSON komut → MAVLink mesaj tanımı. Sistem içi komutlar için None."""
    e = j["eylem"]
    if e == "kalk":
        return {"mesaj": "COMMAND_LONG", "komut": "MAV_CMD_NAV_TAKEOFF",
                "id": MAV_CMD_NAV_TAKEOFF, "param7": j["irtifa"]}
    if e == "in":
        return {"mesaj": "COMMAND_LONG", "komut": "MAV_CMD_NAV_LAND", "id": MAV_CMD_NAV_LAND}
    if e == "eve_dön":
        return {"mesaj": "COMMAND_LONG", "komut": "MAV_CMD_NAV_RETURN_TO_LAUNCH",
                "id": MAV_CMD_NAV_RETURN_TO_LAUNCH}
    if e == "bekle":
        return {"mesaj": "COMMAND_LONG", "komut": "MAV_CMD_NAV_LOITER_UNLIM",
                "id": MAV_CMD_NAV_LOITER_UNLIM, "süre_s": j.get("süre")}
    if e == "git":
        dx, dy = YON_VEKTORU[j["yön"]]
        return {"mesaj": "SET_POSITION_TARGET_LOCAL_NED", "frame": MAV_FRAME_BODY_OFFSET_NED,
                "type_mask": YALNIZ_KONUM_MASKESI,
                "x": dx * j["mesafe"], "y": dy * j["mesafe"], "z": 0}
    if e == "irtifa":
        return {"mesaj": "SET_POSITION_TARGET_LOCAL_NED", "frame": MAV_FRAME_BODY_OFFSET_NED,
                "type_mask": YALNIZ_KONUM_MASKESI, "x": 0, "y": 0, "z": -j["değişim"]}  # NED: aşağı +
    if e == "dön":
        return {"mesaj": "COMMAND_LONG", "komut": "MAV_CMD_CONDITION_YAW",
                "id": MAV_CMD_CONDITION_YAW, "param1": j["açı"], "param2": 30,
                "param3": 1 if j["yön"] == "sağ" else -1, "param4": 1}
    if e == "hız":
        return {"mesaj": "COMMAND_LONG", "komut": "MAV_CMD_DO_CHANGE_SPEED",
                "id": MAV_CMD_DO_CHANGE_SPEED, "param1": 1, "param2": j["değer"], "param3": -1}
    return None  # onay / iptal / reddet: araca gönderilmez


def donustur(kaynak: str):
    """Kaynak kod → (json_listesi, mavlink_listesi)."""
    duz = ac(ayristir(kaynak))
    jsonlar = [json_komut(k) for k in duz]
    return jsonlar, [mavlink_mesaji(j) for j in jsonlar]


if __name__ == "__main__":
    import sys
    kod = sys.argv[1] if len(sys.argv) > 1 else "kalk 3; tekrarla 2 { git ileri 2; dön sağ 90; }; in;"
    j, m = donustur(kod)
    print(json.dumps(j, ensure_ascii=False, indent=1))
    print(json.dumps(m, ensure_ascii=False, indent=1))
