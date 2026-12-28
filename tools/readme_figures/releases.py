"""National release comparison and an example of a within-cell transfer."""
from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import text, num


def household_gain(data, width):
    """Two pairs of bars with separate scales and fixed labels."""
    wide = width == kit.WIDE
    panel = (width - 100) / 2 if wide else width - 72
    title = "Can the households fit their cells?"
    description = "Germany. The minimum shortfall fell by 69.3 percent and the count of cells above five by 80.6 percent."
    body = [text(title, 36, 57, 36, kit.TEXT, 500)]
    if wide:
        body.append(text(f"{data['cells']:,} cells of 100 m", width - 36, 56, 27, kit.MUTED, 400, "end"))
    style = ""
    for i, (metric, label) in enumerate([("minimum_deficit", "Minimum shortfall in people"),
                                         ("above_five", "Cells short by more than five")]):
        old, new = data[metric]
        x, y = (36 + (panel+28)*i, 93) if wide else (36, 93 + 260*i)
        run = panel-52
        body.extend([f'<rect x="{x}" y="{y}" width="{panel}" height="238" rx="18" fill="{kit.PANEL}"/>',
                     text(label, x+26, y+43, 26, kit.TEXT, 500),
                     text(f"−{100*(1-new/old):.1f}%", x+panel-26, y+44, 32, kit.GREEN, 500, "end")])
        for j, (version, value, color) in enumerate([("v8",old,kit.MUTED),("v8.1 and v9",new,kit.PUBLISHED)]):
            top = y+94+82*j
            body.extend([text(version,x+26,top,25,color,500),
                         text(f"{value:,}",x+panel-26,top,28,kit.TEXT,500,"end"),
                         f'<rect x="{x+26}" y="{top+13}" width="{run}" height="19" rx="6" fill="{kit.LINE}"/>',
                         f'<rect x="{x+26}" y="{top+13}" width="{num(run*value/old)}" height="19" rx="6" fill="{color}"/>'])
        # A marker moves across the distance removed. The bars stay readable at every frame.
        gap = run*(old-new)/old
        style += kit.loop(f"drop{i}", "0%,10%{transform:none;opacity:0}16%{opacity:1}"
                          f"46%,66%{{transform:translateX(-{num(gap)}px);opacity:1}}"
                          f"78%,100%{{transform:translateX(-{num(gap)}px);opacity:0}}","6s ease-in-out")
        body.append(f'<g class="motion drop{i}"><path d="M{x+26+run} {y+181}v34" stroke="{kit.GREEN}"'
                    f' stroke-width="4" stroke-linecap="round"/></g>')
    return kit.document(width, 366 if wide else 626, title, description, style, body), {
        k:data[k] for k in ("cells","minimum_deficit","above_five")}


def fuel_transfer(data, width):
    """A proportional flow diagram of one square's combined within-cell transfers."""
    wide = width == kit.WIDE
    electricity, gas = data["electricity"], data["gas"]
    amount = electricity[0]-electricity[1]
    to_gas = gas[1]-gas[0]
    rest = amount-to_gas
    desc = (f"Within {data['children']} cells a total of {amount:.2f} dwellings shifts from electricity "
            f"to gas ({to_gas:.2f}) and other fuels ({rest:.2f}). Each cell keeps its total.")
    title = "Balancing heating fuels"
    body = [text(title,36,55,36,kit.TEXT,500),
            text(f"1 km  /  {data['children']} cells",width-36,53,25,kit.MUTED,400,"end")]
    left, right = (310, width-322) if wide else (220,width-225)
    start, end = 230, 160
    scale = 116/amount
    mid = start+to_gas*scale/2
    split = start+to_gas*scale
    body.extend([text("Electricity",36,218,30,kit.TEXT,500),text(f"−{amount:.2f}",36,268,42,kit.RESTORED,500),
                 text("Gas",right+34,end-10,30,kit.TEXT,500),text(f"+{to_gas:.2f}",right+34,end+39,40,kit.PUBLISHED,500),
                 text("Other fuels",right+34,313,28,kit.TEXT,500),text(f"+{rest:.2f}",right+34,357,38,kit.GREEN,500)])
    style = kit.loop("flow","from{stroke-dashoffset:0}to{stroke-dashoffset:-100}","2.4s linear")
    # Use equal visual units on the two sides. Dotted center lines show direction only.
    for a,b,thick,color in [(mid-58,end,to_gas*scale,kit.PUBLISHED),
                             ((split+start+116)/2-58,326,rest*scale,kit.GREEN)]:
        dx=(right-left)*.52
        curve = f"M{left} {num(a)}C{num(left+dx)} {num(a)} {num(right-dx)} {num(b)} {right} {num(b)}"
        body.extend([f'<path d="{curve}" stroke="{color}" stroke-width="{num(thick)}" stroke-opacity=".28" fill="none"/>',
                     f'<path d="{curve}" class="motion flow" fill="none" stroke="{color}" stroke-width="3"'
                     ' stroke-dasharray="6 44" stroke-linecap="round"/>',
                     f'<rect x="{right}" y="{num(b-thick/2)}" width="10" height="{num(thick)}" rx="2" fill="{color}"/>'])
    body.extend([f'<rect x="{left-10}" y="{start-58}" width="10" height="116" rx="3" fill="{kit.RESTORED}"/>',
                 f'<path d="M36 391H{width-36}" stroke="{kit.LINE}" stroke-width="2"/>',
                 text("Dwellings per cell stay fixed",36,439,27,kit.MUTED,500),
                 text(f"{data['children']} of {data['children']}",width-36,439,28,kit.GREEN,500,"end")])
    return kit.document(width,474,title,desc,style,body), {
        k:data[k] for k in ("square","children","electricity","gas")}
