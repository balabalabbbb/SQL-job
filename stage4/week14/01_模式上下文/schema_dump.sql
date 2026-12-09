SET NOCOUNT ON;
PRINT '===VERSION===';
SELECT CAST(SERVERPROPERTY('ProductVersion') AS VARCHAR(50)) + ' | ' + CAST(SERVERPROPERTY('Edition') AS VARCHAR(80)) + ' | ' + CAST(SERVERPROPERTY('ProductLevel') AS VARCHAR(30));
PRINT '===TABLES===';
SELECT s.name + '.' + t.name AS tbl, SUM(p.rows) AS rows_cnt
FROM sys.tables t
JOIN sys.schemas s ON s.schema_id = t.schema_id
JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0,1)
GROUP BY s.name, t.name ORDER BY tbl;
PRINT '===COLUMNS===';
SELECT t.name AS tbl, c.column_id, c.name AS col,
       ty.name AS datatype,
       CASE WHEN ty.name IN ('varchar','nvarchar','char','nchar') THEN
            CASE WHEN c.max_length = -1 THEN 'max' ELSE CAST(CASE WHEN ty.name LIKE 'n%' THEN c.max_length/2 ELSE c.max_length END AS VARCHAR(10)) END
            WHEN ty.name IN ('decimal','numeric') THEN CAST(c.precision AS VARCHAR(5))+','+CAST(c.scale AS VARCHAR(5))
            ELSE '' END AS len,
       CASE WHEN c.is_nullable = 1 THEN 'NULL' ELSE 'NOT NULL' END AS nullable,
       CASE WHEN c.is_identity = 1 THEN 'IDENTITY' ELSE '' END AS ident,
       ISNULL(dc.definition,'') AS def
FROM sys.columns c
JOIN sys.tables t ON t.object_id = c.object_id
JOIN sys.types ty ON ty.user_type_id = c.user_type_id
LEFT JOIN sys.default_constraints dc ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
ORDER BY t.name, c.column_id;
PRINT '===PKFK===';
SELECT t.name AS tbl, kc.name AS cons_name, kc.type_desc,
       STUFF((SELECT ', ' + c.name FROM sys.index_columns ic
              JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
              WHERE ic.object_id = kc.parent_object_id AND ic.index_column_id > 0
                AND ic.index_id = kc.unique_index_id
              ORDER BY ic.key_ordinal FOR XML PATH('')), 1, 2, '') AS cols,
       ISNULL(OBJECT_NAME(fkc.referenced_object_id),'') AS ref_tbl,
       ISNULL((SELECT STUFF((SELECT ', ' + rc.name FROM sys.foreign_key_columns f2
              JOIN sys.columns rc ON rc.object_id = f2.referenced_object_id AND rc.column_id = f2.referenced_column_id
              WHERE f2.constraint_object_id = fkc.constraint_object_id
              ORDER BY f2.constraint_column_id FOR XML PATH('')), 1, 2, '')),'') AS ref_cols,
       '' AS on_delete
FROM sys.key_constraints kc
JOIN sys.tables t ON t.object_id = kc.parent_object_id
LEFT JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = kc.object_id
ORDER BY t.name, kc.name;
PRINT '===FKALL===';
SELECT fk.name AS fk_name, OBJECT_NAME(fk.parent_object_id) AS child_tbl,
       STUFF((SELECT ', ' + c.name FROM sys.foreign_key_columns f2
              JOIN sys.columns c ON c.object_id = f2.parent_object_id AND c.column_id = f2.parent_column_id
              WHERE f2.constraint_object_id = fk.object_id ORDER BY f2.constraint_column_id FOR XML PATH('')),1,2,'') AS child_cols,
       OBJECT_NAME(fk.referenced_object_id) AS parent_tbl,
       STUFF((SELECT ', ' + c.name FROM sys.foreign_key_columns f2
              JOIN sys.columns c ON c.object_id = f2.referenced_object_id AND c.column_id = f2.referenced_column_id
              WHERE f2.constraint_object_id = fk.object_id ORDER BY f2.constraint_column_id FOR XML PATH('')),1,2,'') AS parent_cols
FROM sys.foreign_keys fk ORDER BY child_tbl;
PRINT '===CHECK===';
SELECT OBJECT_NAME(cc.parent_object_id) AS tbl, cc.name, cc.definition
FROM sys.check_constraints cc ORDER BY tbl, cc.name;
PRINT '===INDEXES===';
SELECT OBJECT_NAME(i.object_id) AS tbl, i.name, i.type_desc, i.is_unique
FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id
WHERE i.type_desc <> 'HEAP' AND i.is_primary_key = 0 AND i.is_unique_constraint = 0
ORDER BY tbl, i.name;
PRINT '===PROGRAMMABILITY===';
SELECT o.type_desc, OBJECT_NAME(o.object_id) AS name
FROM sys.objects o
WHERE o.type IN ('P','FN','IF','TF','TR','V') AND o.is_ms_shipped = 0
ORDER BY o.type_desc, name;