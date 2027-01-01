# SQLite 查询示例

## 按月统计销售额和订单数
按开票时间统计正向交易，按订单号去重。示例取 2011 年 11 月，实际日期用用户指定的区间。销售额未扣退款。
```sql
SELECT COUNT(DISTINCT invoice_no) AS orders,
       ROUND(SUM(quantity * unit_price), 2) AS sales_gbp
FROM sales
WHERE invoice_date >= '2011-11-01' AND invoice_date < '2011-12-01'
```

## 国家销售额排名
按客户所在国家汇总销售额和订单数。示例取全库销售额前三名。用户指定月份时，在 GROUP BY 前加日期条件。
```sql
SELECT country, COUNT(DISTINCT invoice_no) AS orders,
       ROUND(SUM(quantity * unit_price), 2) AS sales_gbp
FROM sales GROUP BY country
ORDER BY sales_gbp DESC, country LIMIT 3
```

## 商品销量排行榜
按商品编号合并售出件数。商品描述可能改变，用 MIN 选一条代表性描述展示。示例包含全部正向收费行。
```sql
SELECT stock_code, MIN(description) AS example_name, SUM(quantity) AS units
FROM sales GROUP BY stock_code
ORDER BY units DESC, stock_code LIMIT 5
```

## 每月客单价和平均成交单价
客单价按去重订单数，平均成交单价按销售件数。此例覆盖 2011 年 1 月至 11 月的完整月份，金额为未扣退款的英镑数。
```sql
SELECT strftime('%Y-%m', invoice_date) AS month,
       ROUND(SUM(quantity * unit_price) / NULLIF(COUNT(DISTINCT invoice_no), 0), 2) AS aov,
       ROUND(SUM(quantity * unit_price) / NULLIF(SUM(quantity), 0), 2) AS avg_unit_price
FROM sales
WHERE invoice_date >= '2011-01-01' AND invoice_date < '2011-12-01'
GROUP BY month ORDER BY month
```

## 销售额月环比趋势
只比较相邻完整月份。示例排除不完整的 2011 年 12 月。若前一自然月无记录或分母为零，环比为空。
```sql
WITH monthly AS (
  SELECT date(invoice_date, 'start of month') AS m, SUM(quantity * unit_price) AS amount
  FROM sales WHERE invoice_date < '2011-12-01' GROUP BY m
)
SELECT a.m, ROUND(a.amount, 2) AS sales_gbp,
       ROUND(100.0 * (a.amount - b.amount) / NULLIF(b.amount, 0), 2) AS growth_pct
FROM monthly a LEFT JOIN monthly b ON b.m = date(a.m, '-1 month')
ORDER BY a.m
```
