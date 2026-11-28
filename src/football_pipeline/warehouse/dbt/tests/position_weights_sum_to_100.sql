SELECT position, sum(weight) AS total
FROM {{ ref('position_weights') }}
GROUP BY position
HAVING total != 100
