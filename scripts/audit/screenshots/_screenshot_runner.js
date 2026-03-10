
const { chromium } = require('playwright');
(async () => {
    const browser = await chromium.launch();
    const results = [];
    const pages = [["/accessibility/", "accessibility"], ["/analysis/", "analysis"], ["/compare/", "compare"], ["/crypto/", "crypto"], ["/crypto/recommendations/", "crypto_recommendations"], ["/disclaimer/", "disclaimer"], ["/docs/", "docs"], ["/features/", "features"], ["/learn/", "learn"], ["/login/", "login"], ["/market-movers/", "market-movers"], ["/options/", "options"], ["/", "home"], ["/pricing/", "pricing"], ["/privacy/", "privacy"], ["/register/", "register"], ["/robo-advisor/", "robo-advisor"], ["/strategies/community/", "strategies_community"], ["/strategies/create/", "strategies_create"], ["/strategies/leaderboard/", "strategies_leaderboard"], ["/strategies/", "strategies"], ["/strategy-explorer/", "strategy-explorer"], ["/terms/", "terms"]];
    const viewports = [["desktop", 1920, 1080], ["tablet", 768, 1024], ["mobile", 375, 812]];

    for (const [vpName, width, height] of viewports) {
        const context = await browser.newContext({ viewport: { width, height } });
        const page = await context.newPage();
        for (const [url, name] of pages) {
            try {
                const resp = await page.goto('https://strategy-investor.com' + url, { timeout: 15000, waitUntil: 'networkidle' });
                const status = resp ? resp.status() : 0;
                const filename = `${name}_${vpName}.png`;
                await page.screenshot({ path: '/Users/ricardogarciagallego/Desktop/Investment app/robo-advisor/scripts/audit/screenshots/' + filename, fullPage: true });
                results.push({ page: name, viewport: vpName, status, file: filename });
            } catch (e) {
                results.push({ page: name, viewport: vpName, status: 0, error: e.message });
            }
        }
        await context.close();
    }
    await browser.close();
    console.log(JSON.stringify(results));
})();
