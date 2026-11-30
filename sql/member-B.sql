-- =====================================================================
-- sql/member-B.sql  ——  组员 1：指标 03 / 04 / 07
-- 运行：beeline -u jdbc:hive2://<主机>:10000/transit -f sql/member-B.sql
--
-- 依赖 setup/01_create_table.sql 建好的：
--   transit.dwd_card   组长建好的清洗视图（trade_time 已拆成 dt / hh）
--   transit.v_days     统计天数视图（= COUNT(DISTINCT dt)），指标 01 也用它
-- 口径：
--   1. 客流 = 1 条刷卡记录算 1 人次，进站出站都算，不按卡号去重；
--   2. 统计天数 T 一律取 transit.v_days，不自己另算，保证与指标 01 同分母；
--   3. 线路 / 站点按名字整体聚合，同名合并，不拆单线；
--   4. 所有数值保留 4 位小数。
-- 三条 SQL 各自独立、都能单独重跑。
-- =====================================================================


-- ---------------------------------------------------------------------
-- 指标 03  各线路日均客流 = 该线路刷卡条数 / 统计天数 T
--   按 line_name 整体聚合，一条线路一行，dim_key 记线路名。
--   分母用 v_days 里的 days，和指标 01 完全同一个数，所以
--   SUM(metric_03.value) 必然等于 metric_01 的日均刷卡量（差一点是四舍五入）。
--   线路名为空时归入「未知」，不丢弃——丢了会让上面的等式对不上。
-- ---------------------------------------------------------------------
SELECT
  '03'                                                          AS metric_id,
  '各线路日均客流'                                               AS metric_name,
  COALESCE(NULLIF(TRIM(line_name), ''), '未知')                  AS dim_key,
  CAST(ROUND(COUNT(1) / MAX(d.days), 4) AS DECIMAL(20, 4))      AS `value`,
  '人次/天'                                                     AS unit
FROM transit.dwd_card
CROSS JOIN transit.v_days d
GROUP BY COALESCE(NULLIF(TRIM(line_name), ''), '未知')
ORDER BY COUNT(1) DESC, dim_key;


-- ---------------------------------------------------------------------
-- 指标 04  各站点日均客流 = 该站点刷卡条数 / 统计天数 T
--   进站 + 出站都算该站点的客流，一个站点一行，dim_key 记站点名。
--   与 03 同源同口径，所以 SUM(metric_04.value) 也等于指标 01。
--   站点名为空时归入「未知」，理由同上。
-- ---------------------------------------------------------------------
SELECT
  '04'                                                          AS metric_id,
  '各站点日均客流'                                               AS metric_name,
  COALESCE(NULLIF(TRIM(station), ''), '未知')                    AS dim_key,
  CAST(ROUND(COUNT(1) / MAX(d.days), 4) AS DECIMAL(20, 4))      AS `value`,
  '人次/天'                                                     AS unit
FROM transit.dwd_card
CROSS JOIN transit.v_days d
GROUP BY COALESCE(NULLIF(TRIM(station), ''), '未知')
ORDER BY COUNT(1) DESC, dim_key;


-- ---------------------------------------------------------------------
-- 指标 07  客流空间集中度 = 客流前 10 的站点客流之和 / 全部站点客流之和
--   分子分母同乘 1/T，所以这个指标与统计天数无关，只有 1 个数。
--   并列处理：客流降序，客流相同按站点名升序，ROW_NUMBER 严格取前 10 个，
--   这样换谁来跑结果都一样（避免并列第 10 名时两个人的名单不同）。
--   站点数不足 10 个时结果自然是 1（全取）。
-- ---------------------------------------------------------------------
WITH st AS (
  SELECT COALESCE(NULLIF(TRIM(station), ''), '未知') AS station,
         COUNT(1) AS pax
  FROM transit.dwd_card
  GROUP BY COALESCE(NULLIF(TRIM(station), ''), '未知')
),
rk AS (
  SELECT station,
         pax,
         ROW_NUMBER() OVER (ORDER BY pax DESC, station ASC) AS rn
  FROM st
)
SELECT
  '07'                                                          AS metric_id,
  '客流空间集中度'                                               AS metric_name,
  '全网'                                                        AS dim_key,
  CAST(ROUND(
         CAST(SUM(IF(rn <= 10, pax, 0)) AS DOUBLE) / SUM(pax)
       , 4) AS DECIMAL(20, 4))                                  AS `value`,
  '比例'                                                        AS unit
FROM rk;
