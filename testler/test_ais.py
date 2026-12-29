import asyncio
import json
from datetime import datetime, timezone

import websockets

import ais

SIMDI = datetime(2027, 1, 5, 8, tzinfo=timezone.utc)


def konum(mmsi=271000001, lat=44.1417, lon=28.779, **ek):
    return {"MessageType": "PositionReport",
            "MetaData": {"MMSI": mmsi, "ShipName": "OCEAN STAR   ",
                         "time_utc": "2027-01-05 07:59:01.123456789 +0000 UTC"},
            "Message": {"PositionReport": {
                "UserID": mmsi, "Valid": True, "Latitude": lat, "Longitude": lon,
                "Sog": 0.1, "NavigationalStatus": 1, **ek}}}


def statik(mmsi=271000001, **ek):
    return {"MessageType": "ShipStaticData", "MetaData": {"MMSI": mmsi},
            "Message": {"ShipStaticData": {
                "UserID": mmsi, "Valid": True, "ImoNumber": 9074729, "Name": "OCEAN STAR@@@",
                "Type": 70, "MaximumStaticDraught": 7.4, "Destination": "TR SSX",
                "Eta": {"Month": 1, "Day": 9, "Hour": 6, "Minute": 30}, **ek}}}


def test_konum_mesaji():
    g = ais.coz(konum(), SIMDI)
    assert g["zaman"] == datetime(2027, 1, 5, 7, 59, 1, tzinfo=timezone.utc)
    assert (g["lat"], g["hiz"], g["nav_durum"], g["ad"]) == (44.1417, 0.1, 1, "OCEAN STAR")


def test_ais_bilinmiyor_degerleri():
    assert ais.coz(konum(lat=91, lon=181), SIMDI) is None
    g = ais.coz(konum(Sog=102.3, NavigationalStatus=15), SIMDI)
    assert g["hiz"] is None and g["nav_durum"] is None
    s = ais.coz(statik(ImoNumber=0, MaximumStaticDraught=0, Type=0, Destination="@@@",
                       Eta={"Month": 0, "Day": 0, "Hour": 24, "Minute": 60}), SIMDI)
    assert [s[a] for a in ("imo", "draft", "tip", "varis", "eta")] == [None] * 5


def test_statik_mesaj():
    g = ais.coz(statik(), SIMDI)
    assert (g["imo"], g["ad"], g["draft"], g["varis"], g["eta"]) == (
        9074729, "OCEAN STAR", 7.4, "TR SSX", "09.01 06:30 UTC")


def test_imo_kontrol_hanesi():
    assert ais.imo_gecerli(9074729)
    assert not any(map(ais.imo_gecerli, (9074728, 0, None, 123, "abcdefg")))


def test_abonelik_bicimi():
    a = ais.abonelik("K")
    assert set(a) == {"APIKey", "BoundingBoxes", "FilterMessageTypes"}
    for (guney, bati), (kuzey, dogu) in a["BoundingBoxes"]:
        assert guney < kuzey and bati < dogu


def _sunucuyla(davranis, sure=1.0):
    async def calistir():
        async with websockets.serve(davranis, "127.0.0.1", 0) as s:
            port = s.sockets[0].getsockname()[1]
            return await ais.topla(f"ws://127.0.0.1:{port}", "GIZLI-ANAHTAR", sure)
    return asyncio.run(calistir())


def test_dinleme_birlestirir():
    async def sunucu(ws):
        assert json.loads(await ws.recv())["APIKey"] == "GIZLI-ANAHTAR"
        await ws.send(json.dumps(statik()).encode())     # ikili cerceve de gelebilir
        await ws.send(json.dumps({"MessageType": "SubscriptionConfirmation",
                                  "Message": {"CompressionEnabled": True}}))
        await ws.send("bozuk json")
        await ws.send(json.dumps(konum()))
        await ws.wait_closed()
    toplam, hata = _sunucuyla(sunucu)
    g = toplam.gemiler[271000001]
    assert hata is None and toplam.mesaj == 2
    assert (g["imo"], g["lat"], g["nav_durum"]) == (9074729, 44.1417, 1)


def test_reddedilen_anahtar_yeniden_denenmez_ve_loga_yazilmaz(caplog):
    baglanti = []

    async def sunucu(ws):
        baglanti.append(1)
        await ws.recv()
        await ws.send(json.dumps({"error": "Api Key GIZLI-ANAHTAR Is Not Valid"}))
        await ws.wait_closed()
    toplam, hata = _sunucuyla(sunucu, 5)
    assert len(baglanti) == 1 and toplam.mesaj == 0
    assert "reddetti" in hata and "GIZLI" not in hata + caplog.text


def test_kopan_baglanti_yenilenir():
    baglanti = []

    async def sunucu(ws):
        baglanti.append(1)
        await ws.recv()
        if len(baglanti) == 1:
            return
        await ws.send(json.dumps(konum()))
        await ws.wait_closed()
    toplam, hata = _sunucuyla(sunucu, 3.5)
    assert len(baglanti) == 2 and toplam.mesaj == 1 and hata is None
