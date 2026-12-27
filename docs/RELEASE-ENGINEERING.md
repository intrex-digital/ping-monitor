# Release Engineering

## Bundle validation

Run:

```powershell
npm run build
npm run test:e2e
python scripts/qa_smoke.py
```

The production bundle is expected to split chart, React, icon, query and route chunks. No route
should be larger than 500 KB unless profiling proves it is necessary.

## Browser smoke

Playwright runs public-page and login-field smoke cases. Full browser CI starts the application
against PostgreSQL and then runs the Chromium smoke suite.

## 24-hour soak

The bounded hermetic soak driver is:

```powershell
python scripts/soak_500.py --duration-seconds 86400 --report-every 5
```

Production soak evidence must also record missed cycles, probe backlog, database outages,
notification retries, remote-probe failure and steady memory growth.

## Clean Windows matrix

The release gate remains:

- Windows 10 clean install, upgrade and uninstall
- Windows 11 clean install, upgrade and uninstall
- Windows Server clean install, service restart and PostgreSQL backup/restore
