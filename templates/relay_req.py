# Request side of a cut loop. Adapted from concore 0mq/funcall_zmq2.py; filled in by water_place.py.
import time 
import concore

print("funcall using ZMQ via concore")

# Initialize ZMQ REQ port using concore
concore.init_zmq_port(
    port_name = {{PORT_NAME}},
    port_type="connect",
    address="tcp://{{HOST}}:" + {{PORT}},
    socket_type_str="REQ" 
)

# Standard concore initializations
concore.delay = 0.07        
concore.simtime = 0
concore.default_maxtime(100) 
init_simtime_u_str = "[0.0, 0.0, 0.0]"
init_simtime_ym_str = "[0.0, 0.0, 0.0]"

u = concore.initval(init_simtime_u_str)
ym = concore.initval(init_simtime_ym_str) 

print(f"Initial u: {u}, ym: {ym}, concore.simtime: {concore.simtime}, concore.simtime: {concore.simtime}")
print(f"Max time: {concore.maxtime}")

while concore.simtime < concore.maxtime:
    while concore.unchanged(): 
        # Assuming concore.iport['{{IN_EDGE}}'] is a file port (e.g., from cpymax.py)
        u = concore.read(concore.iport['{{IN_EDGE}}'], "u", init_simtime_u_str)
        # time.sleep(concore.delay) # Optional: if file reads are too fast in a loop

    data_to_send_u = [concore.simtime] + u
    
    concore.write({{PORT_NAME}}, "u_signal", data_to_send_u)

    received_ym_data = concore.read({{PORT_NAME}}, "ym_signal", init_simtime_ym_str)

    if isinstance(received_ym_data, list) and len(received_ym_data) > 0:
        response_time = received_ym_data[0]
        if isinstance(response_time, (int, float)):
            concore.simtime = response_time 
            ym = received_ym_data[1:]      
        else:
            print(f"Warning: Received ZMQ data's first element is not time: {received_ym_data}. Using as is.")
            ym = received_ym_data 
    else:
        print(f"Warning: Received unexpected ZMQ data format: {received_ym_data}. Using default ym.")
        ym = concore.initval(init_simtime_ym_str) 

    # Assuming concore.oport['{{OUT_EDGE}}'] is a file port (e.g., to cpymax.py)
    concore.write(concore.oport['{{OUT_EDGE}}'], "ym", ym)
    
    print(f"funcall ZMQ u={u} ym={ym} time={concore.simtime}")

print("funcall retry=" + str(concore.retrycount))

concore.terminate_zmq()