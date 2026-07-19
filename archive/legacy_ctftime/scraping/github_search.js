(() => {
    // GitHub often A/B tests different search layouts. 
    // This script attempts to find repo links using multiple common selectors.

    const selectors = [
        'a[data-testid="result-title-a"]', // Modern React layout
        '.search-title > a',               // Classic search layout
        '.repo-list-item h3 a',            // Older list layout
        'div[data-testid="results-list"] h3 a' // Generic container match
    ];

    let links = [];

    for (const selector of selectors) {
        const elements = document.querySelectorAll(selector);
        if (elements.length > 0) {
            // Found a matching layout
            links = Array.from(elements).map(el => el.href);
            break;
        }
    }

    // Fallback: Scan all links for strictly "User/Repo" patterns if specific selectors fail
    if (links.length === 0) {
        const allLinks = Array.from(document.querySelectorAll('a'));
        links = allLinks
            .map(el => el.href)
            .filter(href => {
                // Regex matches https://github.com/User/Repo (and excludes sub-paths like /issues, /pulls)
                // It ensures there are exactly two path segments after the domain.
                const match = href.match(/^https:\/\/github\.com\/([^\/]+)\/([^\/]+)\/?$/);
                return match && !['login', 'join', 'features', 'topics', 'collections'].includes(match[1]);
            });
    }

    return [...new Set(links)]; // Return unique links
})();
