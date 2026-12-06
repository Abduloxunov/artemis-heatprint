const path = require('node:path');
const compression = require('compression');
const express = require('express');

const app = express();
const publicDirectory = path.join(__dirname, 'outputs', 'app');
const port = Number(process.env.PORT ?? 3000);

app.disable('x-powered-by');
app.use(compression());
app.use(express.static(publicDirectory));

app.listen(port, '0.0.0.0', () => {
  console.log(`HeatPrint listening on port ${port}`);
});
