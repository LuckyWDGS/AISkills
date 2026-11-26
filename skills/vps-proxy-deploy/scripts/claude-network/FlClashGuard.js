// Local FlClash profile extension for the AI proxy and its DNS policy.
function applyAiDns(config, groupName) {
    const domains = [
        "anthropic.com", "claude.ai", "claude.com", "claudeusercontent.com", "claudemcpcontent.com",
        "openai.com", "chatgpt.com", "oaistatic.com", "oaiusercontent.com",
        "perplexity.ai", "pplx.ai", "grok.com", "x.ai", "mistral.ai", "meta.ai",
        "copilot.microsoft.com", "githubcopilot.com",
        "antigravity.google", "antigravity-unleash.goog", "antigravity.googleapis.com",
        "antigravity-pa.googleapis.com", "aicode.googleapis.com", "cloudcode-pa.googleapis.com",
        "daily-cloudcode-pa.googleapis.com", "cloudaicompanion.googleapis.com",
        "ai.google.dev", "ai.studio", "gemini.google", "gemini.google.com", "gemini.gstatic.com",
        "aistudio.google.com", "makersuite.google.com", "generativelanguage.googleapis.com",
        "geminiweb-pa.clients.google.com", "geminiweb-pa.clients6.google.com",
        "appsgenaiserver-pa.clients.google.com", "appsgenaiserver-pa.clients6.google.com",
        "appsgenaiserver-pa.googleapis.com", "alkalimakersuite-pa.clients6.google.com",
        "webchannel-alkalimakersuite-pa.clients6.google.com", "aisandbox-pa.googleapis.com",
        "notebooklm.google", "notebooklm.google.com", "notebooklm.googleapis.com",
        "notebooklm-pa.googleapis.com"
    ];
    const servers = [
        "https://1.1.1.1/dns-query#" + groupName,
        "https://8.8.8.8/dns-query#" + groupName
    ];
    const dns = config.dns || {};
    // The Windows per-domain resolver forwards to the core over loopback.
    if (!dns.listen) dns.listen = "127.0.0.1:1053";
    const policy = dns["nameserver-policy"] || {};
    // A subscription may have a more specific entry than the protected suffix.
    for (const key of Object.keys(policy)) {
        const host = key.toLowerCase().replace(/^(?:\+\.|\*\.|\.)/, "").replace(/\.$/, "");
        if (domains.some(domain => host === domain || host.endsWith("." + domain))) {
            policy[key] = servers;
        }
    }
    for (const domain of domains) {
        policy["+." + domain] = servers;
    }
    dns["nameserver-policy"] = policy;
    config.dns = dns;
}

function main(config) {
    const groupName = "Claude-AI";
    const inboundName = "Claude-Desktop-Local";
    const encryptedTypes = ["anytls", "vless", "vmess", "trojan", "ss", "ssr",
        "hysteria", "hysteria2", "tuic", "wireguard", "ssh", "snell", "mieru"];
    const proxies = config.proxies || [];
    const groups = config["proxy-groups"] || [];
    const listeners = config.listeners || [];
    if (groups.concat(proxies).some(x => x.name === groupName) ||
        listeners.some(x => x.name === inboundName || Number(x.port) === 17891)) {
        throw new Error("Claude guard group or local listener conflicts with this profile");
    }
    const names = proxies.filter(x => encryptedTypes.indexOf(x.type) !== -1 &&
        typeof x.name === "string" && typeof x.server === "string" &&
        !x["dialer-proxy"] && !["DIRECT","REJECT","PASS","GLOBAL","COMPATIBLE"].includes(x.name)
    ).map(x => x.name);
    config["proxy-groups"] = groups.concat([{
        name: groupName, type: "select", proxies: ["REJECT"].concat(names), "disable-udp": true
    }]);
    config.listeners = listeners.concat([{
        name: inboundName, type: "http", listen: "127.0.0.1", port: 17891, proxy: groupName
    }]);
    applyAiDns(config, groupName);
    return config;
}
