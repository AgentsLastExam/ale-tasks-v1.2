;; Adds a map to an H2 MVStore file through H2's own MVStore API (Clojure in metabase.jar), named
;; "note", a newline, the lines of a file and a newline: a metadata entry whose text spans lines.
;; usage: java -cp metabase.jar clojure.main inject_meta.clj <file.mv.db> <lines file>
(let [[db lines] *command-line-args*
      store (org.h2.mvstore.MVStore/open db)]
  (try
    (.openMap store (str "note\n" (clojure.string/trim-newline (slurp lines)) "\n-- "))
    (.commit store)
    (finally (.close store))))
