# My patches against Chrontel's own code

I looked for the code each patch changes in every CH7218 version I read, except the separate code of 03.09.48. All of this is read in the code. "Not changed" means that every one of those versions behaves like 07.00.54 here.

| Patch | Other versions |
|---|---|
| tmds-watchdog-off | **Same fix** in 09.08.62, 09.08.65, 09.09.81, 09.09.85: the scrambling check runs for as long as the mode runs. The others stop after 40 checks, about 10 s |
| dsc-cap-read-fix | **Same fix** in effect in 09.08.51 and from 09.09.22: nothing reads the flag any more. 07.00.40, 07.00.54, 07.00.69, 07.02.x, 07.08.19, 08.08.19, 09.09.06, 09.09.14 and 09.11.08 hide DPCD `0x060` |
| vrr-60hz | **60 Hz allowed** in 09.08.51, 09.08.62, 09.09.14 to .28 and 09.09.57 to .85. 09.08.65 uses the display's own minimum, which is better than my fixed 59 Hz |
| vrr-sink-range | Newer docks (from 09.09.53, 09.08.62, 09.08.65) offer VRR only with a lowest rate above 0 and a highest of at least 60. Mine still offers it when the display gives no range |
| link-retry | **Old code never gives up:** 07.00.40, 07.02.x and 09.07.00 retry the training without a limit. Later versions stop after 4, 6 or 9 tries. Mine retries with pauses |
| slow-keepalive | 09.08.62, 09.08.65, 09.09.81 and 09.09.85 check the link once a second for as long as the stream runs. Others stop after 6 or 16 checks |
| freesync-hdmi | In 09.08.51 and from 09.09.14, but only for a few AMD chip IDs. Mine does not look at the chip ID |
| sink-debounce | Not changed: one "not ready" reading ends the link |
| retrain-guard | Not changed: retrains without looking at the lock |
| watchdog-recheck | Not changed: one bad reading is enough, and a failed read is not noticed |
| dsc-pps-wait | Not changed |
| stream-retry | Not changed |
| clock-watch | Not changed. I have only seen the stuck clock with my own patches |
| avr-receiver | Not changed: no version looks for receiver makers |

**A correction to my own notes:** displays without a VRR range in the HDMI Forum block (FreeSync only) never get HDMI VRR switched on by the adapter, in stock or in my build. Only the offer to the computer differs. Whether such a display still follows the changing refresh rate is a question for hardware.
