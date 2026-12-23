-- ===========================================================================
-- analytics_queries.sql
-- Standard, SQLite-compatible analytics against the star schema.
-- Each query joins the fact_sales table to dimensions for slice-and-dice
-- reporting. Run via python/run_queries.py (or the sqlite3 CLI).
-- ===========================================================================

-- @name revenue_by_month
-- Monthly revenue trend using dim_date (conformed time dimension).
SELECT
    d.year,
    d.month,
    d.month_name,
    COUNT(*)                     AS num_sales,
    ROUND(SUM(f.revenue), 2)     AS total_revenue
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.year, d.month, d.month_name
ORDER BY d.year, d.month;

-- @name top_products
-- Top 10 tracks by revenue via dim_product.
SELECT
    p.track_title,
    p.artist,
    p.genre,
    COUNT(*)                     AS times_sold,
    SUM(f.quantity)              AS units,
    ROUND(SUM(f.revenue), 2)     AS total_revenue
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
GROUP BY p.product_key, p.track_title, p.artist, p.genre
ORDER BY total_revenue DESC
LIMIT 10;

-- @name revenue_by_genre
-- Revenue and unit share by music genre.
SELECT
    p.genre,
    COUNT(*)                     AS num_sales,
    SUM(f.quantity)              AS units,
    ROUND(SUM(f.revenue), 2)     AS total_revenue,
    ROUND(AVG(f.revenue), 2)     AS avg_revenue_per_sale
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
GROUP BY p.genre
ORDER BY total_revenue DESC;

-- @name sales_by_plan_segment
-- Customer-segment analysis by subscription plan (dim_customer).
SELECT
    c.plan_type,
    COUNT(DISTINCT c.customer_key) AS customers,
    COUNT(*)                       AS num_sales,
    ROUND(SUM(f.revenue), 2)       AS total_revenue,
    ROUND(SUM(f.revenue) * 1.0 / COUNT(DISTINCT c.customer_key), 2)
                                   AS revenue_per_customer
FROM fact_sales f
JOIN dim_customer c ON f.customer_key = c.customer_key
GROUP BY c.plan_type
ORDER BY total_revenue DESC;

-- @name revenue_by_country
-- Geographic revenue distribution (top 8 countries).
SELECT
    c.country,
    COUNT(DISTINCT c.customer_key) AS customers,
    ROUND(SUM(f.revenue), 2)       AS total_revenue
FROM fact_sales f
JOIN dim_customer c ON f.customer_key = c.customer_key
GROUP BY c.country
ORDER BY total_revenue DESC
LIMIT 8;

-- @name weekend_vs_weekday
-- Does listening/purchasing differ on weekends? (dim_date flag)
SELECT
    CASE WHEN d.is_weekend = 1 THEN 'Weekend' ELSE 'Weekday' END AS day_type,
    COUNT(*)                     AS num_sales,
    ROUND(SUM(f.revenue), 2)     AS total_revenue,
    ROUND(AVG(f.revenue), 2)     AS avg_revenue_per_sale
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY day_type
ORDER BY total_revenue DESC;
