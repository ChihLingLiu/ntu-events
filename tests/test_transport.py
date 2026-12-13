"""A short burst must fit the HTTP accept queue before workers are scheduled."""
import socket
import unittest
import server
class TransportTests(unittest.TestCase):
 def test_pending_connection_burst(self):
  with server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler) as http:
   clients=[]
   try:
    for _ in range(32):
     clients.append(socket.create_connection(http.server_address,timeout=0.5))
    self.assertEqual(len(clients),32)
   finally:
    for client in clients:client.close()
if __name__=='__main__':unittest.main(verbosity=2)
