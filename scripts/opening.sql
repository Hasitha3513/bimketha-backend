CREATE SCHEMA opening_check;
SET LOCAL search_path = opening_check, pg_catalog;
CREATE TABLE outlets (code text PRIMARY KEY);
CREATE TABLE users (id text PRIMARY KEY, email text NOT NULL UNIQUE);
CREATE TABLE grants (
 outlet text REFERENCES outlets, user_id text REFERENCES users,
 role text NOT NULL CHECK(role IN ('manager','reviewer','editor','cashier','warehouse','driver')),
 expires date NOT NULL, PRIMARY KEY(outlet,user_id)
);
CREATE TABLE partners (
 outlet text REFERENCES outlets, user_id text REFERENCES users,
 kind text CHECK(kind IN ('agent','franchise','trade','referrer')),
 PRIMARY KEY(outlet,user_id,kind)
);
CREATE TABLE suppliers (
 outlet text REFERENCES outlets, id text, name text NOT NULL,
 PRIMARY KEY(outlet,id), UNIQUE(outlet,name)
);
CREATE TABLE packs (
 outlet text REFERENCES outlets, sku text, product text NOT NULL,
 grams integer NOT NULL CHECK(grams>0), PRIMARY KEY(outlet,sku)
);
CREATE TABLE lots (
 outlet text, id text, supplier text NOT NULL, product text NOT NULL, grams bigint NOT NULL CHECK(grams>0),
 expiry date NOT NULL, PRIMARY KEY(outlet,id),
 FOREIGN KEY(outlet,supplier) REFERENCES suppliers
);
CREATE TABLE stock (
 outlet text, batch text UNIQUE, lot text NOT NULL, sku text NOT NULL,
 units integer NOT NULL CHECK(units>=0),
 reserved integer NOT NULL CHECK(reserved BETWEEN 0 AND units),
 PRIMARY KEY(outlet,batch), FOREIGN KEY(outlet,lot) REFERENCES lots,
 FOREIGN KEY(outlet,sku) REFERENCES packs
);
CREATE TABLE balances (
 outlet text REFERENCES outlets, account text,
 debit_cents bigint NOT NULL CHECK(debit_cents>=0),
 credit_cents bigint NOT NULL CHECK(credit_cents>=0),
 PRIMARY KEY(outlet,account), CHECK((debit_cents=0)<>(credit_cents=0))
);
