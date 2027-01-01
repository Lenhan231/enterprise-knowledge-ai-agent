-- Made-up shop data for the local Docker setup, 2025-01-01 to 2026-12-31. Not the data of the online demo.
BEGIN;
SELECT setseed(0.42);

INSERT INTO commerce.geography (zip, city, region, district) VALUES
    ('100000', 'Hà Nội', 'North', 'Hoàn Kiếm'), ('180000', 'Hải Phòng', 'North', 'Lê Chân'),
    ('550000', 'Đà Nẵng', 'Central', 'Hải Châu'), ('530000', 'Huế', 'Central', 'Phú Hội'),
    ('700000', 'TP. Hồ Chí Minh', 'South', 'Quận 1'), ('900000', 'Cần Thơ', 'South', 'Ninh Kiều');

INSERT INTO commerce.products (product_id, product_name, category, segment, size, color, price, cogs)
SELECT row_number() OVER (ORDER BY k.n, c.n), k.name || ' ' || c.name, k.category, k.segment,
       (ARRAY['S', 'M', 'L', 'XL'])[1 + (k.n + c.n) % 4], c.name, k.price + c.n * 10000, round((k.price + c.n * 10000) * k.cost)
FROM (VALUES (1, 'Áo thun', 'Casual', 'Basic', 180000, 0.55), (2, 'Áo sơ mi', 'Office', 'Premium', 420000, 0.58),
             (3, 'Quần jean', 'Casual', 'Standard', 520000, 0.60), (4, 'Váy', 'Office', 'Premium', 610000, 0.57),
             (5, 'Áo khoác', 'Outdoor', 'Premium', 780000, 0.62), (6, 'Đồ thể thao', 'Sport', 'Standard', 350000, 0.56))
         AS k(n, name, category, segment, price, cost)
CROSS JOIN (VALUES (1, 'đen'), (2, 'trắng'), (3, 'xanh'), (4, 'đỏ')) AS c(n, name);

INSERT INTO commerce.customers (customer_id, zip, city, signup_date, gender, age_group, acquisition_channel)
SELECT n, g.zip, g.city, DATE '2024-01-01' + n % 360, (ARRAY['female', 'male'])[1 + n % 2],
       (ARRAY['18-24', '25-34', '35-44', '45+'])[1 + n % 4],
       (ARRAY['organic', 'paid_ads', 'referral', 'social'])[1 + n % 4]
FROM generate_series(1, 400) AS n
JOIN (SELECT *, row_number() OVER (ORDER BY zip) AS r FROM commerce.geography) AS g ON g.r = 1 + n % 6;

INSERT INTO commerce.promotions (promo_id, promo_name, promo_type, discount_value, start_date, end_date,
                                 applicable_category, promo_channel, stackable_flag, min_order_value)
SELECT 'PROMO-' || y || '-' || p.n, p.name || ' ' || y, 'percentage', p.discount,
       make_date(y, p.month, 1), make_date(y, p.month, 20), NULL, p.channel, false, 0
FROM generate_series(2025, 2026) AS y
CROSS JOIN (VALUES (1, 'Khuyến mãi hè', 6, 10, 'online'), (2, 'Khuyến mãi cuối năm', 11, 15, 'all_channels'))
         AS p(n, name, month, discount, channel);

-- About 10 orders a day, more near the end of the year and in the second year.
INSERT INTO commerce.orders (order_id, order_date, customer_id, zip, order_status, payment_method, device_type, order_source)
SELECT o.n, o.day, c.customer_id, c.zip,
       CASE WHEN o.chance < 0.88 THEN 'delivered' WHEN o.chance < 0.95 THEN 'cancelled' ELSE 'returned' END,
       (ARRAY['cod', 'credit_card', 'e_wallet'])[1 + o.n % 3], (ARRAY['mobile', 'desktop', 'tablet'])[1 + o.n % 3],
       (ARRAY['organic_search', 'paid_search', 'social_media', 'direct'])[1 + o.n % 4]
FROM (SELECT row_number() OVER (ORDER BY d.day, s.n)::int AS n, d.day::date AS day, random() AS chance,
             1 + floor(random() * 400)::int AS customer
      FROM generate_series(DATE '2025-01-01', DATE '2026-12-31', INTERVAL '1 day') AS d(day)
      CROSS JOIN LATERAL generate_series(1, (7 + extract(month FROM d.day) / 2
          + 2 * (extract(year FROM d.day) - 2025) + floor(random() * 3))::int) AS s(n)) AS o
JOIN commerce.customers AS c ON c.customer_id = o.customer;

INSERT INTO commerce.order_items (order_id, product_id, quantity, unit_price, discount_amount, promo_id)
SELECT i.order_id, p.product_id, i.quantity, p.price, round(i.quantity * p.price * coalesce(m.discount_value, 0) / 100), m.promo_id
FROM (SELECT o.order_id, o.order_date, s.n, 1 + (o.order_id * 7 + s.n * 5) % 24 AS product, 1 + floor(random() * 3)::int AS quantity
      FROM commerce.orders AS o CROSS JOIN LATERAL generate_series(1, 1 + o.order_id % 2) AS s(n)) AS i
JOIN commerce.products AS p ON p.product_id = i.product
LEFT JOIN commerce.promotions AS m ON i.order_date BETWEEN m.start_date AND m.end_date AND i.order_id % 3 = 0;

INSERT INTO commerce.payments (order_id, payment_method, payment_value, installments)
SELECT o.order_id, o.payment_method, sum(i.quantity * i.unit_price - i.discount_amount), 1
FROM commerce.orders AS o JOIN commerce.order_items AS i USING (order_id)
WHERE o.order_status <> 'cancelled' GROUP BY o.order_id;

INSERT INTO commerce.shipments (order_id, ship_date, delivery_date, shipping_fee)
SELECT order_id, order_date + 1, order_date + 3 + order_id % 4, 20000 + 5000 * (order_id % 4)
FROM commerce.orders WHERE order_status <> 'cancelled';

INSERT INTO commerce.returns (return_id, order_id, product_id, return_date, return_reason, return_quantity, refund_amount)
SELECT 'RET-' || o.order_id, o.order_id, i.product_id, o.order_date + 10,
       (ARRAY['wrong_size', 'defective', 'changed_mind'])[1 + o.order_id % 3], i.quantity, i.quantity * i.unit_price - i.discount_amount
FROM commerce.orders AS o
JOIN (SELECT DISTINCT ON (order_id) * FROM commerce.order_items ORDER BY order_id, order_item_id) AS i USING (order_id)
WHERE o.order_status = 'returned';

INSERT INTO commerce.reviews (review_id, order_id, product_id, customer_id, review_date, rating, review_title)
SELECT 'REV-' || o.order_id, o.order_id, i.product_id, o.customer_id, o.order_date + 12, r.rating,
       (ARRAY['Rất tệ', 'Chưa tốt', 'Bình thường', 'Tốt', 'Rất tốt'])[r.rating]
FROM commerce.orders AS o
JOIN (SELECT DISTINCT ON (order_id) * FROM commerce.order_items ORDER BY order_id, order_item_id) AS i USING (order_id)
CROSS JOIN LATERAL (SELECT (ARRAY[5, 4, 4, 5, 3, 5, 2, 4, 5, 1])[1 + (o.order_id / 4) % 10] AS rating) AS r
WHERE o.order_status = 'delivered' AND o.order_id % 4 = 0;

INSERT INTO commerce.sales (date, revenue, cogs, demo_provenance)
SELECT o.order_date, sum(i.quantity * i.unit_price - i.discount_amount), sum(i.quantity * p.cogs),
       '{"source": "docker/db/sample_data.sql"}'
FROM commerce.orders AS o JOIN commerce.order_items AS i USING (order_id) JOIN commerce.products AS p USING (product_id)
WHERE o.order_status <> 'cancelled' GROUP BY o.order_date;

-- One stock count per product at the end of every month.
WITH sold AS (
    SELECT (date_trunc('month', o.order_date) + INTERVAL '1 month - 1 day')::date AS day, i.product_id, sum(i.quantity)::int AS units
    FROM commerce.orders AS o JOIN commerce.order_items AS i USING (order_id)
    WHERE o.order_status <> 'cancelled' GROUP BY 1, 2
), stock AS (
    SELECT *, CASE WHEN (product_id + extract(month FROM day)::int) % 9 = 0 THEN 0
                   ELSE (units * (0.5 + (product_id % 5) * 0.6))::int END AS on_hand
    FROM sold
)
INSERT INTO commerce.inventory (snapshot_date, product_id, stock_on_hand, units_received, units_sold, stockout_days,
                                days_of_supply, fill_rate, stockout_flag, overstock_flag, reorder_flag, sell_through_rate,
                                product_name, category, segment, year, month)
SELECT s.day, s.product_id, s.on_hand, s.units + s.on_hand / 4, s.units, CASE WHEN s.on_hand = 0 THEN 4 ELSE 0 END,
       round(s.on_hand * 30.0 / s.units, 1), CASE WHEN s.on_hand = 0 THEN 0.87 ELSE 0.98 END,
       s.on_hand = 0, s.on_hand > 2 * s.units, s.on_hand < 0.7 * s.units, round(s.units::numeric / (s.units + s.on_hand), 3),
       p.product_name, p.category, p.segment, extract(year FROM s.day), extract(month FROM s.day)
FROM stock AS s JOIN commerce.products AS p USING (product_id);

INSERT INTO commerce.web_traffic (date, sessions, unique_visitors, page_views, bounce_rate, avg_session_duration_sec, traffic_source)
SELECT d.day, v.sessions, v.sessions * 8 / 10, v.sessions * 4, 0.35 + s.n * 0.03, 120 + s.n * 15, s.name
FROM generate_series(DATE '2025-01-01', DATE '2026-12-31', INTERVAL '1 day') AS d(day)
CROSS JOIN (VALUES (1, 'organic_search'), (2, 'paid_search'), (3, 'social_media'), (4, 'direct')) AS s(n, name)
CROSS JOIN LATERAL (SELECT 150 + 40 * s.n + (extract(doy FROM d.day)::int * 13 * s.n) % 90 AS sessions) AS v;

REFRESH MATERIALIZED VIEW commerce.dashboard_promotions_by_year;
REFRESH MATERIALIZED VIEW commerce.dashboard_logistics_by_year_region;
REFRESH MATERIALIZED VIEW commerce.dashboard_promotions_by_campaign;
COMMIT;
ANALYZE;
