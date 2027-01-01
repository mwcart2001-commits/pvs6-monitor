# UI Walkthrough

The PVS6 Monitoring System UI is a single page. Live values are always shown at the top, and three buttons below them switch between views:

- **Energy Summary** — energy by day, week, month or year (shown first)  
- **Panel Status** — readings for each panel  
- **Dynamic Power** — power over the course of a day  

---

## Live Values

- **Solar Generation** — current solar power output (kW)  
- **Home Load** — current power consumption of the home (kW)  
- **Net Power** — solar minus home load (kW); green when producing more than the home uses, red when using more  
- **Grid Import** — power currently being drawn from the grid (kW)  

---

## Energy Summary

Bars show generation and home use in kWh, and a line shows grid import (+) or export (−).

- Choose **Day**, **Week**, **Month** or **Year**; Day shows each hour  
- Use the arrows or the date picker to move to another period  
- **Export CSV** downloads the selected period  

---

## Panel Status

One tile per panel, arranged by its position on the roof (R1C1, R1C2, etc.).

- Choose **Power**, **Voltage**, **Current** or **Temperature**  
- Tile color indicates panel status  

This view helps identify underperforming or offline panels.

![Panel Layout](images/status-panels.png)

---

## Dynamic Power

A line chart of production, consumption and grid power (kW) over the selected day. Useful for seeing ramps, dips, and cloud effects.

![Dynamic Power](images/dashboard-instant-power.png)

---

## Mobile Behavior

The dashboard is designed to remain usable on smaller screens:

- Charts stack vertically  
- System overview cards wrap into multiple rows  
- Text and numbers remain legible on mobile devices  

![Mobile View](images/ui-mobile.png)

---

## Future UI Enhancements

Planned improvements include:

- Additional context on net vs. grid power  
- Visual indicators for import vs. export  
- More detailed per‑panel metrics in the Panel Status view  


