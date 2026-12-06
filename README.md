# ECU Logger

**Pomysł i projekt: Car Calibration**

Darmowy logger danych z ECU przez złącze OBD. Wybierasz sterownik, zaznaczasz parametry, klikasz START,
a program pokazuje wartości na żywo i zapisuje je do pliku CSV (otworzysz go w Excelu, Datazap, MegaLogViewer).

Na start obsługuje:

| Profil | Co to jest |
|---|---|
| **VAG Simos18.1 / 18.10 (EA888 Gen3)** | Golf 7 GTI/R, Octavia RS, Leon Cupra, S3 8V, TT 8S… 52 parametry: doładowanie i zadane, wastegate, przepływ, zapłon i korekty stuków na cylinder, lambda, ciśnienia paliwa, moment rzeczywisty i żądany, temperatury. Fabryczny soft, bez żadnych łatek. |
| **OBD-II uniwersalny** | Każde auto benzynowe od 2001 r. (diesel od 2004): obroty, prędkość, obciążenie, MAP, MAF, zapłon, korekty paliwa, temperatury. |

Kolejne sterowniki dodaje się plikiem profilu, bez zmian w programie (patrz niżej).

## Czego potrzebujesz

* Windows 10/11 (działa też na Linuksie z SocketCAN).
* Interfejs:
  * **J2534**, np. Tactrix OpenPort 2.0 (zainstaluj sterownik producenta; program sam znajdzie urządzenie), albo
  * **Macchina A0 / ESP32 z BridgeLEG** (USB, wybierasz port COM).
* Zapłon ON. Logować można na postoju i w trakcie jazdy. Logowanie tylko czyta dane, nic nie zapisuje w ECU.

## Uruchomienie

* **Wersja .exe**: pobierz `ECU_Logger_x86.exe` (dla Tactrix i większości interfejsów J2534, które mają 32-bitowe sterowniki)
  albo `ECU_Logger_x64.exe` (dla interfejsów z 64-bitowym sterownikiem). Instalacja nie jest potrzebna.
* **Z kodu źródłowego**: Python 3.10+ (32-bit dla Tactrix), `setup_windows.bat`, potem `start.bat`.

## Jak logować

1. Wybierz profil sterownika, interfejs i urządzenie J2534.
2. Zaznacz parametry (klik na nazwie). „Domyślne” zaznacza zestaw do logowania doładowania i zapłonu.
   Mniej parametrów = więcej odczytów na sekundę.
3. START. Plik zapisuje się w `Dokumenty\ECU Logger`. STOP kończy log.
4. Format CSV: „Excel PL” (średnik, przecinek dziesiętny) albo „standard” (przecinek, kropka – dla Datazap itp.).

## Dodawanie innych ECU (profile)

Profil to jeden plik `.json` w folderze profili (przycisk **Folder profili**, czyli `%APPDATA%\ECU Logger\profiles`):

```json
{
 "name": "Mój sterownik",
 "protocol": "uds22",          // "uds22" (ReadDataByIdentifier) albo "obd01" (OBD-II usługa 01)
 "txid": "0x7E0", "rxid": "0x7E8",
 "max_per_request": 8,          // ile parametrów w jednym zapytaniu
 "channels": [
  {"name": "Engine Speed", "unit": "rpm", "id": "F40C", "length": 2, "signed": false,
   "formula": "x / 4", "var": "rpm", "group": "Silnik", "default": true},
  {"name": "MAP", "unit": "kPa", "id": "39C0", "length": 2, "formula": "x / 10", "var": "map"},
  {"name": "Boost", "unit": "bar", "formula": "(map - 100) / 100"}
 ]
}
```

* `x` to surowa wartość z ECU (big-endian, `length` bajtów, `signed` ze znakiem).
* `var` nadaje wartości nazwę, której mogą używać inne wzory. Kanał bez `id` jest wyliczany z innych.
* Wzory obsługują `+ - * / ** % ( )`, `min`, `max`, `abs`, `round`. Nie wykonują żadnego kodu, więc profil od obcej osoby jest bezpieczny.
* **Importuj listę VW_Flash…** zamienia plik parametrów z VW_Flash (`parameters_22*.csv`) na profil.
* **Importuj PDX…** robi profil z pliku PDX (ODX) do Twojego sterownika – dla Simos18 to ok. 800 parametrów zamiast 52.
  Taki profil zostaje tylko na Twoim komputerze. Nie publikuj go, bo zawiera dane producenta.

Profile wbudowane leżą w `ecu_logger/profiles/`. Nowy profil możesz dodać przez pull request.

## Wiersz poleceń

```
python -m ecu_logger profiles
python -m ecu_logger channels vag_simos18_uds22
python -m ecu_logger import-pdx MOJ_PLIK.pdx "Mój Simos"
python -m ecu_logger log vag_simos18_uds22 --interface J2534 --seconds 60
python -m ecu_logger log obd2_generic --interface SYMULATOR      (test bez auta)
```

## Budowanie .exe

Lokalnie: `build_exe.bat`. Automatycznie: GitHub Actions (`.github/workflows/build.yml`) buduje wersje x86 i x64
po wypchnięciu tagu `v*` i dołącza je do Release.

## Licencja

MIT (patrz `LICENSE`), © Car Calibration. Program korzysta z kodu i danych projektu VW_Flash (bri3d, BSD-2) – szczegóły w `THIRD_PARTY_NOTICES.md`.
Nie jest powiązany z Volkswagen AG ani z producentami ECU. Używasz na własną odpowiedzialność. Nie loguj w trakcie jazdy po drogach publicznych,
jeśli nie jest to bezpieczne – najlepiej, gdy log obsługuje pasażer.
