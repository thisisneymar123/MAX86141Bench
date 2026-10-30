# MAX86141 Raw Acquisition Host

Experimental on-body raw acquisition software. The board and software are not
qualified medical equipment and do not establish human-contact safety. No SpO2,
HbO/HbR or diagnostic result is produced. Before connecting a person, the operator
must independently establish electrical isolation, insulated enclosure, suitable
optical/thermal exposure and safe skin contact. Software cannot verify these.

## Run

From the repository root, with Python3 and Tk installed:

```powershell
python -m pip install -r host/requirements.txt
python -m host.app
```

Only the exact C8/MAX USB identity303A:1001 /80456B2C1BC8 can be opened. ECG is
excluded. Connect verifies OFF; every Start performs a fresh probe and powered
health check before a1..60s capture. Wear records three sequential LED exposures
and two PPG channels at nominal25frames/s. Single LED and dark are also available.
STOP and window-close request ordered shutdown and fresh OFF confirmation. If
OFF is unverified, remove MAX power rather than assuming the closed port is safe.
No automatic restart/current adjustment or firmware flashing occurs.

Modes require the corresponding firmware. Wear specifically requires protocol1
WEAR_CONFIG plus bounded WEAR_SYNC metadata; old firmware cannot pass wear data
validation. Physical currents and spectra are not measured by this application.

## Data

Each capture creates a unique prefix and four local files: `.raw.bin` (unaltered
serial bytes), `.device.log` (decoded device lines), `.csv` (original ADC values
with a derived frame index), and `.json` (settings, outcome and validation).
Dark CSV also keeps raw8192-biased values; metadata records offset_counts8192.
Wavelength mapping660/770/850nm is user supplied, not a spectral calibration.
Elapsed values are FIFO-read timestamps, not exact conversion times. Duplicate
elapsed values are retained. Complete wear frames have six ordered words; no
missing frame/tag repair, deduplication or interpolation is performed.

Completion requires formal device PASS, same-run diagnostics, exact raw/CSV/tx
count closure, no residual serial tail and final verified OFF. The nominal frame
count allows+/-1 endpoint frame; this is not a clock-accuracy certification.
The view wavelength selector changes the display only, not saved data.

## Offline Demo And Tests

```powershell
python -m host.app --demo --auto-start --seconds 5 --quit-after 7
python -m unittest discover -s host/tests -v
```

Demo never imports pyserial or opens any port. Its files are prefixed SIMULATED,
metadata never claims hardware completion/OFF verification, and its curves are
synthetic. `--screenshot path.png` is a demo-only QA option requiring Pillow; it
captures only this application window. No real on-body test has been performed
by adding or building this host.
