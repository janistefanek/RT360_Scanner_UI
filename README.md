# RT360 Scanner

RT360 je sustav za 360° fotografsko skeniranje predmeta izrađen na bazi Raspberry Pi 5 s dvije Pi kamere V3 i Arduino upravljanim koračnim motorom. Aplikacija je napisana u Pythonu (Flask) i dostupna je putem web sučelja u lokalnoj mreži.

## Hardver

- **Raspberry Pi 5** — glavni računalni modul
- **2× Raspberry Pi Camera Module 3** (IMX708) — s autofokusom, klize po nosaču
- **Arduino** s koračnim motorom **28BYJ-48** i drajverom **ULN2003** — rotira platformu
- **3D printani nosač** — nadogradnja originalnog RT360 dizajna

## Spajanje na skener

### 1. Provjera IP adrese u lokalnoj mreži

```bash
arp -a
```

Skener se pojavljuje kao uređaj s MAC adresom `2c:cf:67:5a:d8:b7` na adresi na primjer `192.168.0.108`.

### 2. SSH pristup

```bash
ssh RT360@192.168.0.108
```

- **Korisnik:** `RT360`
- **Lozinka:** `raspberry5`
- **Port:** 22 (zadani)

### 3. Web sučelje

Otvori u pregledniku na bilo kojem uređaju u istoj mreži:

```
http://192.168.0.108:5001/
```

## Pokretanje aplikacije

Aplikacija se nalazi na putanji `/home/RT360/RT360_scaner/`.

### Provjera radi li već aplikacija

```bash
ps aux | grep python
```

Ako je pokrenuta, vidjet ćeš redak sličan ovome:

```
RT360  904  3.0  3.2  ...  /usr/bin/python3 /home/RT360/RT360_scaner/app_RT360.py
```

### Pokretanje

```bash
cd /home/RT360/RT360_scaner
python3 app_RT360.py
```

### Zaustavljanje

```bash
pkill -f app_RT360.py
```

ili ubij konkretan proces po PID-u:

```bash
kill npr.904
```

## Softver

- **Backend:** Python 3, Flask, Picamera2, OpenCV, pyserial
- **Frontend:** HTML/CSS/JavaScript (Apple-stil sučelje)
- **OS:** Raspberry Pi OS (Bookworm)
- **Serijska komunikacija:** Arduino na `/dev/ttyACM0`, 115200 baud

## Arduino programi

Arduino ima 6 programa odabranih fizičkom tipkom, označenih bojom RGB LED-ice:

| Program | Boja       | Opis                                         |
| ------- | ---------- | -------------------------------------------- |
| 1       | Zelena     | Puni okret bez zaustavljanja                 |
| 2       | Crvena     | Kontinuirana vrtnja                          |
| 3       | Plava      | Koraci od 90°                                |
| 4       | Ljubičasta | Koraci od 45°                                |
| 5       | Tirkizna   | Koraci od 30°                                |
| 6       | Roze       | Koraci od 5.625° — namijenjeno za skeniranje |

Program 6 je zadano odabran pri paljenju i koristi se za automatsko skeniranje putem web aplikacije (64 koraka = 360°).

## Poveznice

- [Picamera2 dokumentacija](https://datasheets.raspberrypi.com/camera/picamera2-manual.pdf)
- [CAD model nosača](https://cad.onshape.com/documents/63ecde2190418fba67f2fb9b/w/8bdd8ba014811db917c3541b/e/cbe620df5bb5ad7eb854756c)
- [Foto šator (AliExpress)](https://vi.aliexpress.com/item/1005003505429319.html)
