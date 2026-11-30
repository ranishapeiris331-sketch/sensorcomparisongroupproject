# Future improvement: reconsider the Tracking verdict (currently "tie")

Written 2026-11-23, while preparing the presentation. Nothing in the deck was changed.

## Where we are
- First draft: Tracking = NSE (NSE wins 3 of 4 tracking measures).
- Changed 2026-11-20 to **tie**, because the team's main concern is that NSE gives one object multiple IDs.
- Result with the tie: NSE 55 : Ouster 45 (fixed weights), 50 : 50 (equal weights) -> "no clear overall winner".

## The four tracking measures (shared pipeline)
| Measure | Ouster | NSE | Better |
|---|---|---|---|
| Tracks shorter than 1 s | 36.5 % | 7.7 % | NSE (flattered: NSE starts a track only after about 1 s) |
| Median track length | 2.1 s | 5.2 s | NSE |
| Apparent ID switches | 1,130 (32.2 %) | 408 (22.9 %) | NSE |
| IDs per real road user | 1.48 | 1.65 | Ouster |

## Supporting evidence from the earlier analysis (`analysisByArman/tables/`)
Cross-sensor definition (the other sensor's matched object is the reference, common area only, window 07:34:29-07:44:00):
- IDs per object: NSE 2.26, Ouster 1.61
- Pedestrians / cyclists / motorcycles: NSE 3.05, Ouster 1.94 (strongest point for the VRU focus)
- Vehicles: NSE 1.22, Ouster 1.04
- Objects split into more than one ID: NSE 47.6 %, Ouster 29.4 %
- But the stitching-based fragmentation ratio (2 s / 3 m) is a tie: NSE 1.345, Ouster 1.352.
  So NSE's extra IDs come mainly from duplicate boxes, not from tracks being cut and restarted.

## Suggestion: consider scoring Tracking = Ouster
Reasons:
- Tracking asks "does one road user keep one ID?"; IDs per object is the direct measure and Ouster wins it in both analyses.
- The gap is largest for pedestrians and cyclists.
- NSE's wins (short tracks, track length) are partly by design: it only outputs a track after about 1 s.

Reasons to keep the tie:
- NSE does keep an ID longer once it has one.
- The IDs-per-object gap in the shared pipeline is small (1.48 vs 1.65).
- NSE's duplicate boxes are already penalised under Detection; Ouster winning Tracking too would count them twice.
- The weights were fixed before the results; a late verdict change that flips the headline can look like tuning.

## Effect on the headline (estimate, NOT yet computed)
| Tracking verdict | Overall |
|---|---|
| NSE (first draft) | NSE better supported under both weight sets |
| Tie (current deck) | No clear winner |
| Ouster | Ouster likely better supported under both weight sets |

Tracking (30 %) is the swing criterion: the verdict decides the overall result.

## To do
- [ ] Rescore with Tracking = Ouster in `combined_results/` (fixed and equal weights) and check the totals.
- [ ] Decide as a team whether to change the verdict, and write the reason down.
- [ ] Optionally add the cross-sensor IDs-per-object numbers (esp. VRU 1.94 vs 3.05) to the tracking slide as supporting evidence.
- [ ] Say openly in the talk: "Tracking is the swing criterion; we chose the tie."
