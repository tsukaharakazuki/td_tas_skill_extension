-- Stage: order items from the staged lines (Hive). One row per valid line.
SELECT
  l.time
  , l.time AS purchase_time
  , l.order_key
  , l.line_key
  , l.product_key
  , l.category_key
  , l.quantity
  , l.line_amount
  , l.product_mapping_status
FROM {{STAGE}}lines l
