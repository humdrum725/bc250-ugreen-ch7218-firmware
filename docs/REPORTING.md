# Reporting a problem

1. Run the logger while you use the adapter: `sudo python3 tools/ch7218-watch.py --log-dir ch7218-logs`.
2. When something happens, note the time (a phone clock is fine) and what you saw.
3. Afterwards: `sudo python3 tools/ch7218-report.py --log-dir ch7218-logs --around "YYYY-MM-DD HH:MM"`.
   It asks five questions (when, what you saw and for how long, what you were doing, what brought it back, your display
   chain) and writes one text file.
4. **Read the file before posting.** It masks host name, user name, IP and MAC addresses and leaves out EDID serial
   numbers and dates, but check it yourself.
5. Open an issue and attach the file. Say which release (07.00.NN) you run, or "stock".

Most useful right now: reports of the stuck HDMI clock (TV "no signal" while the adapter stays connected), short black
flashes on monitors and TVs, and anything with an AV receiver other than the Denon AVR-S760H.
