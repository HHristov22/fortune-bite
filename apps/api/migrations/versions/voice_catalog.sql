-- Product names only. The synthesis engine still uses its six original IDs.
UPDATE voices AS v SET label=c.label, active=c.active
FROM (VALUES ('woman','Яна',false), ('woman2','Мила',true), ('woman3','Рая',false),
             ('man','Камен',false), ('man2','Борис',true), ('man3','Алекс',true))
     AS c(id,label,active)
WHERE v.id=c.id;
