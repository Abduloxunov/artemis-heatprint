/* Server switch. null = static mode (GitHub Pages, file://): no server is ever called.
   When the app is served by the HeatPrint API (api/main.py), the API replaces this file with
   { apiUrl: "api/v1" } and the receipt screen gains the project register. Add ?server=off to the URL
   to force static mode even then. */
window.HP_CONFIG = { apiUrl: null };
