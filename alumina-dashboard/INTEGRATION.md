# Add ALUMINA to another project

## Current repository connection

The new header button uses the relative `/simulator` route. `serve.py` redirects that route to the India map (`http://127.0.0.1:8502/` by default). `launch.py` starts both surfaces and keeps the target aligned with `--map-port`.

For static hosting under a different server, configure the equivalent `simulator` redirect beside the 3D dashboard, or change the button's `href` in `dist/index.html` to the deployed India map URL. Include `navigation.css`, `assets/daisyui-button.css` and its licence along with the original assets. This navigation opens the map; it does not transmit a selected 3D stage, equipment state or sensor values to the simulator.

## Use the existing page as a dashboard route

Copy the **contents** of `dist/` into your project's static/public directory, for example:

```text
public/alumina/index.html
public/alumina/style.css
public/alumina/app.js
public/alumina/assets/...
```

Configure your existing server to serve that directory. The dashboard uses relative asset paths, so keep the four entries together. Visit `/alumina/index.html` through your project's server.

No build step or npm installation is needed for the dashboard itself. Your existing project may still require its normal build/start commands.

## Embed it inside an existing page

For an HTML-based application:

```html
<iframe
  src="/alumina/index.html"
  title="Aluminium processing dashboard"
  style="display:block;width:100%;height:100dvh;border:0"
  allow="fullscreen"
></iframe>
```

An iframe keeps the dashboard's CSS, scrolling and JavaScript separate from the surrounding application. Ensure your project's framing policy permits its own static content.

If you want the dashboard merged directly into an existing framework's components, first adapt the page structure and CSS to that framework. Do not simply import `app.js` as a component: it expects the HTML element IDs in `index.html` and initialises document-wide event listeners and two 3D scenes.

## Customise the current source

| Change | Where to start |
| --- | --- |
| Brand, navigation and section headings | `dist/index.html` |
| Colours, spacing, typography and mobile layout | CSS variables and rules in `dist/style.css` |
| Stage names, descriptions, input/output and notes | `stages` array at the beginning of `dist/app.js` |
| Scroll position and stage selection | `showStage`, `stageGeometry`, `goStage`, `syncScroll` |
| Energy tasks and demonstration power values | `tasks` array |
| Time-of-use cost calculation | `taskCost`, `solveSchedule`, `updateSchedule` |
| Procedural machinery geometry | `init3D` and its `model` function |
| Lighting, camera and rotation | `rendererFor` and the animation loop inside `init3D` |
| Diagram download | Handler for `download-map` in `dist/app.js` |

## Connect your own data later

The current frontend has no API endpoint or live-data connection. Keep the process narrative separate from measured operating values. Add the API/WebSocket/MQTT bridge your existing project uses, and map its data into dedicated dashboard fields.

The energy model is a four-task educational example. Its labels, durations and power levels are not measurements and should not be presented as live values. Replace or extend that model when your project's real requirements are known.

Keep backend credentials on your server. Do not place service secrets in the browser JavaScript.

## Hosting

Serve HTML as `text/html`, JavaScript as `text/javascript` and CSS as `text/css`. All runtime assets are included locally, so there are no required external CDN calls. WebGL is used for the interactive 3D view, with local SVGs as fallback.

The package deliberately contains no Site-specific deployment identity or Git credentials. Deploy the `dist/` contents using your own project's hosting process.
