/* All prose shown in the app, in one place, so the team can edit wording without touching app.js.
   Numbers are not written here: app.js fills them in from the data files, so a re-run stays consistent. */
window.HP_COPY = {
  tagline: "Tashkent's heat price list, measured from the city's own land changes",
  map: {
    title: "Where Tashkent is hot",
    intro: "Summer land surface temperature from Landsat 8/9 (June–August, late-morning overpass). Clouds, shadows and uncertain pixels are removed with QA_PIXEL and ST_QA. The anomaly is the difference from the city median on the same day, so hot and mild summers compare fairly.",
    hotspotRule: "Persistent hotspot: a 30 m pixel that is at least one standard deviation hotter than the city mean on at least half of the clear days of 2022–2026 (at least 10 observations), in patches of 3 or more pixels.",
    priorityRule: "Cooling priority: heat × residents × lack of greenery, each as a percentile; the top 10 % of inhabited cells that are also in the hottest quarter, grouped into areas and ranked by residents × degrees.",
  },
  time: {
    title: "Time machine",
    intro: "Every summer since 2014. Click any place to see how its heat changed and what its land became. Drag the year, or press play.",
    eventStudy: "Fields that became built-up, aligned on the year buildings first appear in the land-cover map, compared with matched fields that stayed fields. Flat for years, a ramp while the land is cleared, then a lasting step.",
  },
  receipt: {
    title: "Heat Receipt",
    intro: "Draw a site, choose what it becomes, and get its heat bill: the change on site, how far it spreads, who lives there, and how much tree canopy would make it heat-neutral.",
    drawHelp: "Click on the map to add corners. Click the first corner, double-click, or press Finish to close the shape.",
    footer: "Surface temperature on clear summer days, not air temperature. Prices are averages over Tashkent's own 2017–2023 land changes; a single site can differ.",
  },
  about: {
    title: "How HeatPrint works",
    lead: "Between 2017 and 2023 Tashkent turned thousands of hectares of fields into housing, and a few into parks and ponds. Each change is a natural experiment: we compare the place with similar places that did not change and read off how many degrees the change added. Those measurements become a price list, and the price list prints a Heat Receipt for any plan.",
    steps: [
      ["map", "Map", "Where it is hot now, who lives there, what drives it and where to cool first."],
      ["time", "Time machine", "Every summer since 2014: watch fields become built-up and the heat follow."],
      ["receipt", "Heat Receipt", "Draw a site, choose a plan, get its heat bill and the tree canopy that would cancel it."],
      ["proof", "Proof", "Back-test on unseen sites, placebo tests, a hot day kept out of all calculations."],
    ],
    items: [
      ["1", "Interactive web map", "this app", "map"],
      ["2", "Land surface temperature", "Map → Map layers → Land surface temperature", "map"],
      ["3", "Heat hotspots", "Map → persistent hotspots (outlines, persistence layer); Proof → places everyone knows", "map"],
      ["4", "District statistics", "Map → Districts table", "map"],
      ["5", "Factors", "Map → What drives the heat", "map"],
      ["6", "Relationships and models", "Map → What drives the heat; Proof", "proof"],
      ["7", "Priority areas", "Map → Where to cool first", "map"],
      ["8", "Reproducible pipeline", "README: install, python -m src.fetch, python -m src.run", ""],
      ["9", "Stability over years", "Map → Do hotspots stay put?; Time machine", "time"],
    ],
    data: [
      ["Landsat 8/9 Collection 2 Level-2 (surface temperature, reflectance)", "USGS, public domain, via Microsoft Planetary Computer"],
      ["IO LULC annual land cover 10 m, 2017–2023", "Impact Observatory / Esri, CC BY 4.0"],
      ["WorldPop 2025 population, 100 m", "WorldPop, CC BY 4.0"],
      ["Copernicus DEM GLO-30", "ESA / Copernicus"],
      ["District boundaries", "© OpenStreetMap contributors, ODbL"],
    ],
    keys: "Keys: 1–4 switch screens · Space plays the time machine · ← → change the year · Enter / Esc finish or cancel a drawing · ? opens this window",
  },
  proof: {
    title: "Why trust the receipt",
    intro: "Every price is tested on places the model never saw, against fake treatments that should show nothing, and on a hot summer day kept out of all calculations.",
    benchTitle: "7 · Places everyone knows",
    benchIntro: "Zones taken from OpenStreetMap by their tags and size only, never by temperature: markets, parking, industry and rail yards should be hot; parks, woods and water should be cool. Each dot is one zone's mean 2022–2026 anomaly on our map. Click a dot to find it on the map.",
    benchStrict: "The strict test, every hot zone hotter than every cool zone, does not pass. Not as expected:",
    benchCredit: "Zones © OpenStreetMap contributors, ODbL; selected by src/benchmarks.py using tags and area only, never LST.",
  },
};
