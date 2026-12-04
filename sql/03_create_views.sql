/*
    E-Commerce Data Integration & Analytics Pipeline
    Script: 03_create_views.sql
    Purpose: Create the four analytical views over the completed star schema.
    Database: ECommerceDW

    Notes:
    - Views do not modify or duplicate source/fact data.
    - vw_Monthly_Sales excludes DateKey = 0 because the actual month is unknown.
    - Unknown customer/product members remain visible in their respective views.
*/

USE ECommerceDW;
GO

/* 1. Overall sales summary. Includes all fact rows, including rows
      associated with Unknown dimension members. */
CREATE OR ALTER VIEW analytics.vw_Sales_Summary
AS
SELECT
    COUNT_BIG(*) AS SalesLineCount,
    COUNT(DISTINCT f.Order_ID) AS OrderCount,
    COALESCE(SUM(f.Quantity), CONVERT(DECIMAL(18, 2), 0)) AS TotalQuantity,
    COALESCE(SUM(f.GrossSales), CONVERT(DECIMAL(18, 2), 0)) AS GrossSales,
    COALESCE(SUM(f.DiscountAmount), CONVERT(DECIMAL(18, 2), 0)) AS DiscountAmount,
    COALESCE(SUM(f.NetSales), CONVERT(DECIMAL(18, 2), 0)) AS NetSales,
    SUM(CASE WHEN f.IsPriceImputed = 1 THEN 1 ELSE 0 END) AS ImputedPriceLineCount,
    SUM(CASE WHEN f.CustomerKey = 0 THEN 1 ELSE 0 END) AS UnknownCustomerLineCount,
    SUM(CASE WHEN f.ProductKey = 0 THEN 1 ELSE 0 END) AS UnknownProductLineCount,
    SUM(CASE WHEN f.DateKey = 0 THEN 1 ELSE 0 END) AS UnknownDateLineCount
FROM dw.Fact_Sales AS f;
GO

/* 2. Sales grouped by product. Unknown Product is retained as a group. */
CREATE OR ALTER VIEW analytics.vw_Product_Sales
AS
SELECT
    p.ProductKey,
    p.ProductID,
    p.ProductName,
    p.Brand,
    p.Category,
    CASE WHEN p.ProductKey = 0 THEN CONVERT(BIT, 1) ELSE CONVERT(BIT, 0) END AS IsUnknownProduct,
    COUNT_BIG(*) AS SalesLineCount,
    COUNT(DISTINCT f.Order_ID) AS OrderCount,
    COALESCE(SUM(f.Quantity), CONVERT(DECIMAL(18, 2), 0)) AS QuantitySold,
    COALESCE(SUM(f.GrossSales), CONVERT(DECIMAL(18, 2), 0)) AS GrossSales,
    COALESCE(SUM(f.DiscountAmount), CONVERT(DECIMAL(18, 2), 0)) AS DiscountAmount,
    COALESCE(SUM(f.NetSales), CONVERT(DECIMAL(18, 2), 0)) AS NetSales,
    SUM(CASE WHEN f.IsPriceImputed = 1 THEN 1 ELSE 0 END) AS ImputedPriceLineCount
FROM dw.Fact_Sales AS f
INNER JOIN dw.Dim_Product AS p
    ON f.ProductKey = p.ProductKey
GROUP BY
    p.ProductKey,
    p.ProductID,
    p.ProductName,
    p.Brand,
    p.Category;
GO

/* 3. Sales grouped by customer. Unknown Customer is retained as a group. */
CREATE OR ALTER VIEW analytics.vw_Customer_Sales
AS
SELECT
    c.CustomerKey,
    c.CustomerID,
    c.FirstName,
    c.LastName,
    c.City,
    c.Country,
    CASE WHEN c.CustomerKey = 0 THEN CONVERT(BIT, 1) ELSE CONVERT(BIT, 0) END AS IsUnknownCustomer,
    COUNT_BIG(*) AS SalesLineCount,
    COUNT(DISTINCT f.Order_ID) AS OrderCount,
    COALESCE(SUM(f.Quantity), CONVERT(DECIMAL(18, 2), 0)) AS QuantitySold,
    COALESCE(SUM(f.GrossSales), CONVERT(DECIMAL(18, 2), 0)) AS GrossSales,
    COALESCE(SUM(f.DiscountAmount), CONVERT(DECIMAL(18, 2), 0)) AS DiscountAmount,
    COALESCE(SUM(f.NetSales), CONVERT(DECIMAL(18, 2), 0)) AS NetSales,
    SUM(CASE WHEN f.IsPriceImputed = 1 THEN 1 ELSE 0 END) AS ImputedPriceLineCount
FROM dw.Fact_Sales AS f
INNER JOIN dw.Dim_Customer AS c
    ON f.CustomerKey = c.CustomerKey
GROUP BY
    c.CustomerKey,
    c.CustomerID,
    c.FirstName,
    c.LastName,
    c.City,
    c.Country;
GO

/* 4. Monthly sales. DateKey = 0 is intentionally excluded because
      a missing order date must not be assigned to an arbitrary month. */
CREATE OR ALTER VIEW analytics.vw_Monthly_Sales
AS
SELECT
    d.YearNumber,
    d.MonthNumber,
    d.MonthName,
    COUNT_BIG(*) AS SalesLineCount,
    COUNT(DISTINCT f.Order_ID) AS OrderCount,
    COALESCE(SUM(f.Quantity), CONVERT(DECIMAL(18, 2), 0)) AS QuantitySold,
    COALESCE(SUM(f.GrossSales), CONVERT(DECIMAL(18, 2), 0)) AS GrossSales,
    COALESCE(SUM(f.DiscountAmount), CONVERT(DECIMAL(18, 2), 0)) AS DiscountAmount,
    COALESCE(SUM(f.NetSales), CONVERT(DECIMAL(18, 2), 0)) AS NetSales,
    SUM(CASE WHEN f.IsPriceImputed = 1 THEN 1 ELSE 0 END) AS ImputedPriceLineCount
FROM dw.Fact_Sales AS f
INNER JOIN dw.Dim_Date AS d
    ON f.DateKey = d.DateKey
WHERE f.DateKey <> 0
  AND d.YearNumber IS NOT NULL
  AND d.MonthNumber IS NOT NULL
GROUP BY
    d.YearNumber,
    d.MonthNumber,
    d.MonthName;
GO

/* Smoke tests: all four views should execute successfully. */
SELECT * FROM analytics.vw_Sales_Summary;
GO

SELECT TOP (10) *
FROM analytics.vw_Product_Sales
ORDER BY NetSales DESC;
GO

SELECT TOP (10) *
FROM analytics.vw_Customer_Sales
ORDER BY NetSales DESC;
GO

SELECT TOP (20) *
FROM analytics.vw_Monthly_Sales
ORDER BY YearNumber, MonthNumber;
GO

/* Reconciliation check: summary view totals should equal Fact_Sales totals. */
SELECT
    (SELECT COUNT_BIG(*) FROM dw.Fact_Sales) AS FactSalesRows,
    (SELECT SalesLineCount FROM analytics.vw_Sales_Summary) AS ViewSalesLineCount,
    (SELECT COALESCE(SUM(NetSales), 0) FROM dw.Fact_Sales) AS FactNetSales,
    (SELECT NetSales FROM analytics.vw_Sales_Summary) AS ViewNetSales;
GO
