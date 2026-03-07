"""CSS constants for the Cloak audit dashboard."""

MAIN_CSS = """
<style>
.metric-card {
    background: #1e1e2e;
    border-radius: 10px;
    padding: 1.2rem;
    text-align: center;
    border: 1px solid #313244;
}
.metric-card h3 {
    color: #cdd6f4;
    font-size: 0.85rem;
    margin-bottom: 0.3rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}
.metric-card .value {
    font-size: 2rem;
    font-weight: 700;
    color: #89b4fa;
}

.badge {
    display: inline-block;
    padding: 0.2em 0.7em;
    border-radius: 6px;
    font-weight: 600;
    font-size: 0.85rem;
    text-transform: uppercase;
}
.badge-accept { background: #a6e3a1; color: #1e1e2e; }
.badge-refuse { background: #f38ba8; color: #1e1e2e; }
.badge-defer  { background: #fab387; color: #1e1e2e; }

.badge-allow  { background: #a6e3a1; color: #1e1e2e; }
.badge-block  { background: #f38ba8; color: #1e1e2e; }
.badge-review { background: #fab387; color: #1e1e2e; }

.privacy-saw {
    background: #1e1e2e;
    border: 2px solid #a6e3a1;
    border-radius: 10px;
    padding: 1rem;
}
.privacy-never {
    background: #1e1e2e;
    border: 2px solid #f38ba8;
    border-radius: 10px;
    padding: 1rem;
}

.pii-table {
    width: 100%;
    border-collapse: collapse;
}
.pii-table th {
    background: #313244;
    color: #cdd6f4;
    padding: 0.5rem;
    text-align: left;
}
.pii-table td {
    padding: 0.5rem;
    border-bottom: 1px solid #313244;
}
</style>
"""
