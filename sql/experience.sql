CREATE TABLE IF NOT EXISTS experience (
  year INTEGER NOT NULL, sex INTEGER NOT NULL CHECK(sex IN (1,2)),
  smoke INTEGER NOT NULL CHECK(smoke IN (1,2)), age_band INTEGER NOT NULL,
  duration_band INTEGER NOT NULL, exposure REAL NOT NULL CHECK(exposure>0),
  deaths REAL NOT NULL CHECK(deaths>=0), expected REAL NOT NULL CHECK(expected>0),
  cells INTEGER NOT NULL CHECK(cells>0),
  PRIMARY KEY(year,sex,smoke,age_band,duration_band)
);
CREATE VIEW IF NOT EXISTS experience_by_class AS
SELECT year, sex, smoke, SUM(cells) AS cells, SUM(exposure) AS exposure,
       SUM(deaths) AS deaths, SUM(expected) AS expected,
       SUM(deaths)/SUM(expected) AS ae
FROM experience GROUP BY year,sex,smoke;

