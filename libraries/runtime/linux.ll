; Runtime support library for the Linux targets with the GNU system library (Section 7.11),
; written in LLVM IR for the stage 0 compiler (decision 0007). It calls only functions of
; the system library. Every symbol it defines begins with _H0.
;
; It holds the start-up glue of hosted executables and the buffer of standard output that
; print writes into (Section 9.2): text is collected in a static buffer, and the buffer is
; written when a line ends while standard output is a terminal, when it is full, and when
; main returns. Each call of print holds a lock while it adds its text and line feed, so
; lines from different threads never interleave.

; The fixed name keeps the object, and every executable it is linked into, independent of
; the temporary directory where stage 0 compiles it (decision 0007).
source_filename = "linux.ll"

; Where the system passed the command-line arguments and environment, recorded without
; copying them; the process module converts them when a program asks (Section 9.26).
@_H0argumentcount = global i32 0
@_H0arguments = global ptr null
@_H0environment = global ptr null

; The lock of the standard output buffer: a mutex of the GNU system library, whose default
; initializer is all zero bytes. 64 bytes hold the 40 bytes of x86-64 and the 48 bytes of
; 64-bit Arm.
@_H0outputlock = internal global [64 x i8] zeroinitializer, align 16

; The buffer and the number of bytes it holds.
@_H0outputbuffer = internal global [65536 x i8] zeroinitializer, align 16
@_H0outputused = internal global i64 0

; Whether standard output is a terminal, decided once at start-up.
@_H0outputterminal = internal global i1 false

@_H0linefeed = internal constant [1 x i8] c"\0A"

declare i32 @isatty(i32)
declare i64 @write(i32, ptr, i64)
declare ptr @__errno_location()
declare i32 @pthread_mutex_lock(ptr)
declare i32 @pthread_mutex_unlock(ptr)
declare ptr @signal(i32, ptr)
declare void @abort() noreturn nounwind
declare void @llvm.memcpy.p0.p0.i64(ptr, ptr, i64, i1)

; The capacity of @_H0outputbuffer in bytes.
@_H0outputcapacity = internal constant i64 65536

; Standard output.
@_H0standardoutput = internal constant i32 1

; SIGPIPE, the signal that a write to a closed pipe raises, and SIG_IGN, the disposition
; that ignores a signal, on Linux.
@_H0brokenpipesignal = internal constant i32 13
@_H0ignoresignal = internal constant i64 1

; SIG_ERR, what signal returns when it fails.
@_H0signalerror = internal constant i64 -1

; errno of an interrupted call (EINTR on Linux).
@_H0interrupted = internal constant i32 4

; Ends the process when a call of the system library that cannot fail here fails all the
; same. A statically initialized mutex of the default kind, locked and unlocked by its owner,
; and signal with a valid signal number leave the library no documented reason to fail, so a
; failure means a broken system library, which the runtime does not try to survive.
define internal void @_H0require(i1 %succeeded) nounwind {
entry:
  br i1 %succeeded, label %done, label %broken

broken:
  call void @abort()
  unreachable

done:
  ret void
}

; Start-up glue (Section 7.11): records the arguments and environment, ignores SIGPIPE so
; that a write to a closed pipe reports an error instead of ending the process (erratum
; E12), and decides whether standard output is a terminal.
define void @_H0start(i32 %count, ptr %arguments, ptr %environment) nounwind {
entry:
  store i32 %count, ptr @_H0argumentcount
  store ptr %arguments, ptr @_H0arguments
  store ptr %environment, ptr @_H0environment
  %signal = load i32, ptr @_H0brokenpipesignal
  %ignore = load i64, ptr @_H0ignoresignal
  %disposition = inttoptr i64 %ignore to ptr
  %previous = call ptr @signal(i32 %signal, ptr %disposition)
  %error = load i64, ptr @_H0signalerror
  %errorpointer = inttoptr i64 %error to ptr
  %ignored = icmp ne ptr %previous, %errorpointer
  call void @_H0require(i1 %ignored)
  %output = load i32, ptr @_H0standardoutput
  %terminal = call i32 @isatty(i32 %output)
  %isterminal = icmp ne i32 %terminal, 0
  store i1 %isterminal, ptr @_H0outputterminal
  ret void
}

; Writes every byte of a range to standard output, retrying after an interrupted call.
; Write errors end the attempt and are otherwise ignored, as print specifies (Section 9.2).
define internal void @_H0writeall(ptr %bytes, i64 %length) nounwind {
entry:
  %output = load i32, ptr @_H0standardoutput
  br label %loop

loop:
  %done = phi i64 [ 0, %entry ], [ %advanced, %progress ], [ %done, %retry ]
  %finished = icmp uge i64 %done, %length
  br i1 %finished, label %exit, label %attempt

attempt:
  %address = getelementptr inbounds i8, ptr %bytes, i64 %done
  %remaining = sub i64 %length, %done
  %written = call i64 @write(i32 %output, ptr %address, i64 %remaining)
  %progressed = icmp sgt i64 %written, 0
  br i1 %progressed, label %progress, label %failed

progress:
  %advanced = add i64 %done, %written
  br label %loop

failed:
  %negative = icmp slt i64 %written, 0
  br i1 %negative, label %checkerror, label %exit

checkerror:
  %errnoaddress = call ptr @__errno_location()
  %errno = load i32, ptr %errnoaddress
  %eintr = load i32, ptr @_H0interrupted
  %wasinterrupted = icmp eq i32 %errno, %eintr
  br i1 %wasinterrupted, label %retry, label %exit

retry:
  br label %loop

exit:
  ret void
}

; Writes the buffer to standard output and empties it. The caller holds the lock.
define internal void @_H0flush() nounwind {
entry:
  %used = load i64, ptr @_H0outputused
  call void @_H0writeall(ptr @_H0outputbuffer, i64 %used)
  store i64 0, ptr @_H0outputused
  ret void
}

; Begins one call of print: takes the lock.
define void @_H0outputbegin() nounwind {
entry:
  %result = call i32 @pthread_mutex_lock(ptr @_H0outputlock)
  %locked = icmp eq i32 %result, 0
  call void @_H0require(i1 %locked)
  ret void
}

; Adds text to the buffer, writing the buffer first when the text does not fit, and
; writing text larger than the whole buffer directly. The caller holds the lock.
define void @_H0outputwrite(ptr %bytes, i64 %length) nounwind {
entry:
  %capacity = load i64, ptr @_H0outputcapacity
  %used = load i64, ptr @_H0outputused
  %free = sub i64 %capacity, %used
  %fits = icmp ule i64 %length, %free
  br i1 %fits, label %append, label %full

append:
  %destination = getelementptr inbounds i8, ptr @_H0outputbuffer, i64 %used
  call void @llvm.memcpy.p0.p0.i64(ptr %destination, ptr %bytes, i64 %length, i1 false)
  %grown = add i64 %used, %length
  store i64 %grown, ptr @_H0outputused
  ret void

full:
  call void @_H0flush()
  %fitsempty = icmp ule i64 %length, %capacity
  br i1 %fitsempty, label %appendempty, label %direct

appendempty:
  call void @llvm.memcpy.p0.p0.i64(ptr @_H0outputbuffer, ptr %bytes, i64 %length, i1 false)
  store i64 %length, ptr @_H0outputused
  ret void

direct:
  call void @_H0writeall(ptr %bytes, i64 %length)
  ret void
}

; Ends one call of print: adds the line feed, writes the buffer when standard output is a
; terminal, and releases the lock.
define void @_H0outputend() nounwind {
entry:
  call void @_H0outputwrite(ptr @_H0linefeed, i64 1)
  %terminal = load i1, ptr @_H0outputterminal
  br i1 %terminal, label %flush, label %release

flush:
  call void @_H0flush()
  br label %release

release:
  %result = call i32 @pthread_mutex_unlock(ptr @_H0outputlock)
  %unlocked = icmp eq i32 %result, 0
  call void @_H0require(i1 %unlocked)
  ret void
}

; Called when main returns: writes the buffer under the lock and keeps the lock, so text
; that a still running thread prints afterwards is lost, as print specifies (Section 9.2).
define void @_H0finish() nounwind {
entry:
  %result = call i32 @pthread_mutex_lock(ptr @_H0outputlock)
  %locked = icmp eq i32 %result, 0
  call void @_H0require(i1 %locked)
  call void @_H0flush()
  ret void
}
