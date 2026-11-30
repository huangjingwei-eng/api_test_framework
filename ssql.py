1:
select order_no,total_amount,status from orders where deleted_at is NULL and (currentdate()-7)<=created_at and created_at<= currentdate order by created_at desc

2:pay_time = NULL 是查询字段写入了NULL的数据，而不是查询字段是空的
SELECT * FROM orders where pay_time is NULL

3:
select to_char(created_at,'YY-MM-MM'),count(id) from orders where  current_date -7 <=created_at and created_at<= current_date group by to_char(created_at,'YY-MM-MM') order by to_char(created_at,'YY-MM-MM') asc

4:
select user_id,count(id) from orders group by user_id



5:使用 NOT IN 可能数据量大的时候会出现性能问题
select o.* from orders o left join payments p on o.id = p.order_id where p.id is null

6、
select o.* from orders o left join (select order_id, sum(amount) as total_amount from order_items group by order_id) oi on o.id = oi.order_id where o.total_amount != oi.total_amount

7、
select o.* from orders o left_join order_items oi on o.id = oi.order_id where oi.id is null

8:
select * from 
(select *,row_number() over (partition by user_id order by create_at desc) as rank from orders) o where rank = 1

9:
select o.user_id,sum(o.total_amount),sum(case when p.status = 'SUCCESS' then o.total_amount else 0 end) as pay_amount  from orders o left join payments p on o.id = p.order_id group by o.user_id

10:select order_no,count(id) as order_count from orders group by order_no having order_count>=1


11：
select * from orders where id in (select order_id from payments where status='SUCCESS' group by order_id having count(*)>=2)

12：
select * from orders o left join payments p on o.id = p.order_id where (o.status = 'PAID' AND p.pay_time is NULL) or (p.pay_time is not NULL and o.status != 'PAID')



select * from orders where (status = 'PAID' AND pay_time is NULL) or (pay_time is not NULL and status != 'PAID')






Day 2 练习题
第 1 题：每个用户订单数

查询每个用户的订单数，返回 user_id, order_cnt，按下单数降序。要求排除软删除订单。


select  u.id as user_id,count(o.id) as order_cnt from users u left join orders o on u.id = o.user_id and o.deleted_at is  null group by u.id order by  order_cnt desc

第 2 题：下单数大于 3 的用户

查询下单数大于 3 的用户，返回 user_id, order_cnt。要求用 HAVING。

select u.id as user_id,count(o.id) as order_cnt from users u left join orders o on u.id = o.user_id group by u.id having count(o.id) >3 

第 3 题：每个订单的明细汇总金额

查询每个订单的明细总金额，返回 order_id, item_sum。没有明细的订单要不要显示？请说明你的选择。
要显示，可以用来排查没有明细的异常订单，没有明细的异常订单的item_sum会显示为null

select o.id as order_id,sum(i.amount) as item_sum from orders o left join order_items i on o.id = i.order_id group by o.id


第 4 题：订单主表金额与明细汇总不一致

查询 orders.total_amount 与 order_items.amount 汇总金额不一致的订单。要求处理“没有明细”的情况，用 IS DISTINCT FROM 或 COALESCE。

select o.id as order_id,coalesce(sum(i.amount),0) as item_sum from orders o left join order_items i on o.id = i.order_id group by o.id having item_sum != o.total_amount


select * from (select o.id as order_id,o.total_amount as total_amount,coalesce(sum(i.amount),0) as item_sum from orders o left join order_items i on o.id = i.order_id group by o.id) t where total_amount != item_sum



users(id, phone, status, created_at)
orders(id, user_id, order_no, total_amount, status, created_at, pay_time, deleted_at)
order_items(id, order_id, product_id, quantity, amount)
payments(id, order_id, amount, status, created_at)  -- status: SUCCESS/FAILED
第 5 题：每个用户的订单总金额 + 成功支付总金额

查询每个用户的订单总金额、成功支付总金额，返回 user_id, order_amount, pay_amount。
注意：一个用户多订单，一个订单多支付记录，不能 JOIN 后直接 SUM 主表金额。要求先按粒度聚合再关联。


select o.user_id as user_id,sum(o.total_amount) as order_amount,sum(t.amount) as pay_amount from orders o left join (select order_id,sum(amount) from payments where status = 'SUCCESS' group by order_id) t on o.id = t.order_id group by o.user_id




第 6 题：每个订单的成功支付金额

查询每个订单的成功支付总金额，返回 order_id, pay_amount。没有成功支付的订单显示 0。要求用 FILTER 或 CASE WHEN。

select order_id,sum(case when status == 'SUCCESS' then amount else 0 end) as pay_amount from payments group by order_id




users(id, phone, status, created_at)
orders(id, user_id, order_no, total_amount, status, created_at, pay_time, deleted_at)
order_items(id, order_id, product_id, quantity, amount)
payments(id, order_id, amount, status, created_at)  -- status: SUCCESS/FAILED

第 1 题：没有支付记录的订单
查询没有任何支付记录的订单，返回 order_id, order_no。要求用 LEFT JOIN ... WHERE 右表主键 IS NULL 的反连接写法。
select o.order_id,o.order_no from orders o left join payments p on o.id = p.order_id where p.id is null

第 2 题：用 NOT EXISTS 重写第 1 题
用 NOT EXISTS 重写第 1 题。并简要说明：为什么这里不建议用 NOT IN？什么情况下 NOT IN 会查不出数据？

1:select o.order_id,o.order_no from orders o left join payments p on o.id = p.order_id where p.id is null

2：select o.order_id,o.order_no from orders o where not exists (select 1 from payments p where p.order_id = o.id )
说明：not in 性能不好，而且当子查询含有null的时候，not in 直接返回空结果，导致查不出来数据

3： select o.id as order_id,o.order_no as order_no,o.total_amount as total_amount from orders o left join order_items i on o.id = i.order_id where i.id is null
说明：如果 order_items 表有 deleted_at 字段 条件应该放在 on 里面

4：select order_id, order_no from orders where total_amount is null
说明：COUNT(*) 会统计所有的行 ；使用COUNT(total_amount)，total_amount为null的行不会统计进去

5：select id, amount, status, created_at from payments where order_id IS NULL
说明：子查询含有null时，使用not in 会直接返回空结果

6、select o.user_id as user_id,count(*) as order_cnt from orders o left join (select o.user_id as user_id from orders o left join payments p on o.id = p.order_id and p.status = 'SUCCESS' group by o.user_id) t  on o.user_id = t.user_id where t.user_id is not null group by o.user_id