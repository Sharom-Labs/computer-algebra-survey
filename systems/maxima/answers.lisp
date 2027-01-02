;;; Written for the survey: gives an answer as JSON in the form that Maxima keeps inside, [head, argument, ...].
;;; Loaded with Maxima's own function load. Nothing here calculates.
(in-package :maxima)

(defun survey-text (s)
  (with-output-to-string (o)
    (write-char #\" o)
    (loop for c across s do
      (cond ((char= c #\") (write-string "\\\"" o)) ((char= c #\\) (write-string "\\\\" o))
            ((< (char-code c) 32) (write-char #\Space o)) (t (write-char c o))))
    (write-char #\" o)))

(defun survey-json (x o)
  (cond ((integerp x) (format o "~d" x))
        ((floatp x) (let ((*read-default-float-format* 'double-float)) (format o "[\"Real\",~a]" (survey-text (format nil "~s" x)))))
        ((null x) (write-string "\"false\"" o))
        ((eq x t) (write-string "\"true\"" o))
        ((symbolp x) (write-string (survey-text (symbol-name x)) o))
        ((stringp x) (format o "[\"String\",~a]" (survey-text x)))
        ((and (consp x) (consp (car x)) (eq (caar x) 'bigfloat)) (format o "[\"Real\",~a]" (survey-text (coerce (mstring x) 'string))))
        ((and (consp x) (consp (car x)))
         (write-char #\[ o)
         (when (member 'array (cdar x) :test #'eq) (write-string "\"Subscript\"," o))
         (if (symbolp (caar x)) (write-string (survey-text (symbol-name (caar x))) o) (survey-json (caar x) o))
         (loop for y in (cdr x) do (write-char #\, o) (survey-json y o))
         (write-char #\] o))
        (t (write-string "[\"Unknown\"]" o))))

(defvar *survey-start* 0)

(defun $survey_start (name)
  (format t "~%@@{\"start\":~a}~%" (survey-text name))
  (finish-output)
  (setq *survey-start* (get-internal-run-time))
  '$done)

(defun $survey_end (name caught)        ; caught: what errcatch gives
  (let ((ms (round (* 1000 (- (get-internal-run-time) *survey-start*)) internal-time-units-per-second)))
    (format t "~%@@{\"name\":~a,\"milliseconds\":~d" (survey-text name) ms)
    (when (cdr caught)
      (let ((x ($totaldisrep (cadr caught))))
        (format t ",\"text\":~a,\"tree\":" (survey-text (coerce (mstring x) 'string)))
        (survey-json x t)))
    (format t "}~%")
    (finish-output))
  '$done)

(format t "~%@@{\"version\":~a}~%" (survey-text *autoconf-version*))

(defun $survey_keep (result)
  "Maxima deletes the file of a plot when it ends: this keeps a copy. The result is [[script file, ...]], or [] after an error."
  (let ((name (and (cdr result) (consp (cadr result)) (cadr (cadr result)))))
    (when (and (stringp name) (probe-file name))
      (with-open-file (from name)
        (with-open-file (to (concatenate 'string name ".kept") :direction :output :if-exists :supersede)
          (loop for line = (read-line from nil) while line do (write-line line to))))))
  '$done)
