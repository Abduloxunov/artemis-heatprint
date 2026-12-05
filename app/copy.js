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
  proof: {
    title: "Why trust the receipt",
    intro: "Every price is tested on places the model never saw, against fake treatments that should show nothing, and on a hot summer day kept out of all calculations.",
  },
};
