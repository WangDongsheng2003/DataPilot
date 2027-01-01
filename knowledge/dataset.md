# Online Retail 数据字典与导入规则

## 数据来源与时间范围
数据来自 UCI Online Retail，https://archive.ics.uci.edu/dataset/352/online%2Bretail 。本地 sales 覆盖 2010-12-01 至 2011-12-09。2011 年 12 月只到 9 日中午，属于不完整月份，不能直接用它代表全月。超出范围表示没有覆盖，不表示销售额为零。

## 退款、取消单和净销售额
import_retail.py 将原始 541,909 行中发票号以 C 开头的取消记录、数量或单价小于等于零的记录排除，保留 530,104 行。没有保留退款明细，无法从 sales 计算退款率、扣除退货后的净销售额或退款金额。

## 商品与订单字段
sales 每行是一条销售明细。invoice_no 是发票号（订单号），stock_code 是商品编号，description 是商品名称或描述，quantity 是件数，unit_price 是英镑单价。发票号和商品编号都用文本存储。商品可有多种描述。

## 国家和地区字段
country 表示客户所在国家或地区，取值为英文，区别于发货仓库所在地。英国对应 United Kingdom，爱尔兰对应 EIRE，法国对应 France，德国对应 Germany，美国对应 USA。没有省、市字段。

## 交易日期与时间筛选
invoice_date 表示开票时间，格式为 YYYY-MM-DD HH:MM:SS。按月筛选用左闭右开区间，例如 invoice_date >= '2011-11-01' AND invoice_date < '2011-12-01'，避免漏掉月末白天的交易。按月分组用 strftime('%Y-%m', invoice_date)。

## 客户、复购与留存
导入时没有保存 CustomerID，无法把不同订单归属到同一个客户。当前库无法统计去重用户数、复购率、用户留存、新老客或人均消费金额。invoice_no 仅能标识订单，不能代替客户编号。

## 成本和利润
当前库只有成交单价与数量，缺少采购成本、运营成本和费用明细。毛利、毛利率、净利润均无法从本库直接得出。销售额不能替代利润。
