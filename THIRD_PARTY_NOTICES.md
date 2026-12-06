# Third-party notices

* **VW_Flash** (https://github.com/bri3d/VW_Flash), BSD 2-Clause License,
  Copyright (c) 2022-2024 Brian Ledbetter and contributors.
  - `ecu_logger/vendor/vwflash/j2534.py`, `j2534_connection.py`, `usb_isotp_connection.py`: copied unchanged
    (commit 293f46d). Full licence text: `ecu_logger/vendor/vwflash/LICENSE`.
  - `ecu_logger/profiles/vag_simos18_uds22.json`: DID addresses, lengths and formulas taken from
    `logs/csv/parameters_22.csv` (modified: boost in bar, power from ECU torque, groups).
* **udsoncan** (https://github.com/pylessard/python-udsoncan), MIT License.
* **pyserial** (https://github.com/pyserial/pyserial), BSD 3-Clause License.
