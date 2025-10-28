#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Custom iterative DNS resolver with complete logging for assignment
Works with simulated DNS infrastructure in Mininet
"""

import socket
import time
import sys
from dnslib import DNSRecord

# DNS server configuration
ROOT_SERVERS = [
    "198.41.0.4",      # Simulated root server in Mininet
    "199.9.14.201",
    "192.33.4.12",
]

# Fallback to recursive resolver if root servers fail
RECURSIVE_RESOLVER = "8.8.8.8"  # Simulated Google DNS in Mininet
USE_FALLBACK = True

# Cache implementation
DNS_CACHE = {}
CACHE_TTL = 300  # 5 minutes


def check_cache(qname):
    """Check if domain is in cache"""
    if qname in DNS_CACHE:
        entry = DNS_CACHE[qname]
        if time.time() - entry['timestamp'] < CACHE_TTL:
            return entry['response'], "HIT"
        else:
            del DNS_CACHE[qname]
    return None, "MISS"


def iterative_resolve(query_data):
    """Perform iterative DNS resolution with detailed logging"""
    query = DNSRecord.parse(query_data)
    qname = str(query.q.qname)
    log = []
    start_time = time.time()
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    
    # Check cache first
    cached_response, cache_status = check_cache(qname)
    if cached_response:
        log.append({
            "timestamp": timestamp,
            "domain": qname,
            "mode": "Iterative",
            "step": 0,
            "stage": "Cache",
            "server": "Local Cache",
            "rtt": 0.0,
            "response": ["Answer from cache"],
            "cache_status": "HIT"
        })
        total_time = (time.time() - start_time) * 1000
        return cached_response, log, round(total_time, 2), qname
    
    # Start iterative resolution
    current_servers = ROOT_SERVERS[:]
    response = None
    step = 0

    while current_servers and step < 10:
        step += 1
        server = current_servers[0]
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(2)

        send_time = time.time()
        try:
            sock.sendto(query_data, (server, 53))
            data, _ = sock.recvfrom(2048)
            recv_time = time.time()
        except socket.timeout:
            log.append({
                "timestamp": timestamp,
                "domain": qname,
                "mode": "Iterative",
                "step": step,
                "stage": "Timeout",
                "server": server,
                "rtt": None,
                "response": ["No response (timeout)"],
                "cache_status": "MISS"
            })
            sock.close()
            
            # Try next root server if available
            if len(current_servers) > 1:
                current_servers.pop(0)
                continue
            else:
                break

        sock.close()
        rtt = (recv_time - send_time) * 1000
        resp = DNSRecord.parse(data)

        # Determine stage based on step and response
        if step == 1:
            stage = "Root"
        elif len(resp.auth) > 0 and not resp.rr:
            stage = "TLD"
        else:
            stage = "Authoritative"

        # Parse response
        response_summary = []
        records = resp.rr or resp.auth or []
        if records:
            for rr in records:
                response_summary.append(f"{rr.rname} -> {rr.rtype} -> {rr.rdata}")
        else:
            response_summary.append("Referral or empty response")

        log.append({
            "timestamp": timestamp,
            "domain": qname,
            "mode": "Iterative",
            "step": step,
            "stage": stage,
            "server": server,
            "rtt": round(rtt, 2),
            "response": response_summary,
            "cache_status": "MISS"
        })

        # If we got an answer, cache it and return
        if resp.rr:
            response = data
            DNS_CACHE[qname] = {
                'response': data,
                'timestamp': time.time()
            }
            break

        # Extract next servers from additional section
        ns_ips = []
        for rr in resp.ar:
            if rr.rtype == 1:  # A record
                ns_ips.append(str(rr.rdata))

        # If no IPs in additional section, resolve NS names
        if not ns_ips:
            ns_names = [str(rr.rdata) for rr in resp.auth if rr.rtype == 2]
            if not ns_names:
                break

            ns_ips = []
            for ns in ns_names:
                sub_q = DNSRecord.question(ns)
                sub_resp, _, _, _ = iterative_resolve(sub_q.pack())
                if sub_resp:
                    sub_parsed = DNSRecord.parse(sub_resp)
                    for rr in sub_parsed.rr:
                        if rr.rtype == 1:
                            ns_ips.append(str(rr.rdata))

        if not ns_ips:
            break

        current_servers = ns_ips

    # Fallback to recursive resolver if iterative failed
    if not response and USE_FALLBACK:
        step += 1
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(3)
        
        send_time = time.time()
        try:
            sock.sendto(query_data, (RECURSIVE_RESOLVER, 53))
            data, _ = sock.recvfrom(2048)
            recv_time = time.time()
            rtt = (recv_time - send_time) * 1000
            
            resp = DNSRecord.parse(data)
            response_summary = []
            if resp.rr:
                for rr in resp.rr:
                    response_summary.append(f"{rr.rname} -> {rr.rtype} -> {rr.rdata}")
            else:
                response_summary.append("Response received")
            
            log.append({
                "timestamp": timestamp,
                "domain": qname,
                "mode": "Recursive (Fallback)",
                "step": step,
                "stage": "External Resolver",
                "server": RECURSIVE_RESOLVER,
                "rtt": round(rtt, 2),
                "response": response_summary,
                "cache_status": "MISS"
            })
            
            response = data
            DNS_CACHE[qname] = {
                'response': data,
                'timestamp': time.time()
            }
        except socket.timeout:
            log.append({
                "timestamp": timestamp,
                "domain": qname,
                "mode": "Recursive (Fallback)",
                "step": step,
                "stage": "External Resolver",
                "server": RECURSIVE_RESOLVER,
                "rtt": None,
                "response": ["Timeout"],
                "cache_status": "MISS"
            })
        finally:
            sock.close()

    total_time = (time.time() - start_time) * 1000
    return response, log, round(total_time, 2), qname


def main():
    log_file = sys.argv[1] if len(sys.argv) > 1 else "resolver_log.txt"
    
    with open(log_file, "a") as f:
        def log_print(*args, **kwargs):
            msg = " ".join(str(a) for a in args)
            print(msg)
            f.write(msg + "\n")
            f.flush()

        # Header
        header = "\n" + "="*80 + "\n"
        header += f"Custom DNS Resolver - Started at {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        header += "="*80 + "\n"
        f.write(header)
        print(header.strip())

        log_print("Configuration:")
        log_print("  Listening on: 10.0.0.5:53")
        log_print("  Resolution mode: Iterative (Root -> TLD -> Authoritative)")
        log_print("  Fallback resolver:", RECURSIVE_RESOLVER)
        log_print("  Cache: Enabled (TTL:", CACHE_TTL, "seconds)")
        log_print("  Root servers:", ", ".join(ROOT_SERVERS))
        log_print("")
        
        log_print("DNS Listener running on 10.0.0.5:53 ...")
        log_print("Waiting for queries...\n")
        
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("10.0.0.5", 53))

        query_count = 0

        while True:
            data, addr = sock.recvfrom(512)
            query_count += 1
            recv_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
            response, resolution_log, total, qname = iterative_resolve(data)

            # Print detailed log
            log_print("\n" + "-"*80)
            log_print(f"Query #{query_count} | Timestamp: {recv_time} | From: {addr[0]}")
            log_print(f"Domain: {qname}")
            log_print("-"*80)
            
            for entry in resolution_log:
                log_print()
                log_print(f"  [Step {entry['step']}] {entry['stage']} Server")
                log_print(f"    a. Timestamp:        {entry['timestamp']}")
                log_print(f"    b. Domain Queried:   {entry['domain']}")
                log_print(f"    c. Resolution Mode:  {entry['mode']}")
                log_print(f"    d. DNS Server IP:    {entry['server']}")
                log_print(f"    e. Stage:            {entry['stage']}")
                log_print(f"    f. Response/Referral:")
                for resp_line in entry['response']:
                    log_print(f"         {resp_line}")
                log_print(f"    g. RTT:              {entry['rtt']} ms" if entry['rtt'] else f"    g. RTT:              N/A")
                log_print(f"    i. Cache Status:     {entry['cache_status']}")

            log_print()
            log_print(f"  h. Total Resolution Time: {total} ms")
            log_print(f"  Final Status: {'SUCCESS' if response else 'FAILED'}")
            log_print("-"*80 + "\n")

            if response:
                sock.sendto(response, addr)


if __name__ == "__main__":
    main()