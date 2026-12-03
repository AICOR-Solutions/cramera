- **An unexpected error in a route is answered as a 500 instead of closing the
  connection.** A route that failed with anything but a viewer or protocol error, such
  as a `TypeError` from cramera-bridge in a plugin's route, left `socketserver` to
  print it and close the socket: curl said "Empty reply from server" and the page only
  "NetworkError". The viewer now answers `500 Internal Server Error` with the error
  named in the JSON body, `{"error": "TypeError: ..."}`, as its other error answers
  are shaped, and logs the traceback. This holds for every method it answers (#123).
