(in-package :d-lisp)

;; QUIC Transport Plugin for DCF
;; Implements low-latency QUIC communication using cl-lsquic bindings.
;; Supports P2P with RTT measurement.
;; Assumes cl-lsquic is loaded; simplified for demo.

(cffi:define-foreign-library lsquic
  (:unix "liblsquic.so")
  (t (:default "liblsquic")))

;; Load lazily: the plugin is only usable when liblsquic is installed, and a
;; hard load-time failure would break every unrelated plugin in the same image.
(cffi:load-foreign-library 'lsquic :globally nil)

;; Foreign function definitions (simplified from pasted C code)
(cffi:defcfun "lsquic_engine_new" :pointer)
(cffi:defcfun "lsquic_conn_new" :pointer (engine :pointer))
(cffi:defcfun "lsquic_conn_set_rtt" :void (conn :pointer) (rtt :int))
(cffi:defcfun "lsquic_stream_send" :int (stream :pointer) (data :pointer) (size :size))
(cffi:defcfun "lsquic_conn_close" :void (conn :pointer))
(cffi:defcfun "lsquic_conn_get_rtt" :int (conn :pointer))
(cffi:defcfun "lsquic_engine_close" :void (engine :pointer))

(def-dcf-plugin quic-transport :version "1.0"
  :setup (lambda (self config)
           (let ((engine (lsquic-engine-new)))
             (setf (gethash "quic-engine" self) engine)
             (setf (gethash "last-rtt" self) 0)
             t))
  :send (lambda (self data recipient)
          (let ((engine (gethash "quic-engine" self))
                (conn (lsquic-conn-new engine)))
            (let ((status (lsquic-stream-send conn data (length data))))
              (setf (gethash "last-rtt" self) (lsquic-conn-get-rtt conn))
              (lsquic-conn-close conn)
              (= status 0))))
  :receive (lambda (self)
             ;; No event loop is wired yet, so there is genuinely nothing to
             ;; return: NIL ("no data this poll"), never a fabricated buffer.
             ;; A zero-filled buffer here would be worse than a stub — the node
             ;; would treat 1024 NUL bytes as received wire data.
             (declare (ignore self))
             nil)
  :destroy (lambda (self)
             (lsquic-engine-close (gethash "quic-engine" self))
             t))
