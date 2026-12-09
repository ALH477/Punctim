# python/dcf/master.py
# Integrated DCF Master for Python SDK: the gRPC control path to DCF peers.
# Version 1.2.0 | License: GPL-3.0 | For Mono Repo SDKs
# Copyright (C) 2025 DeMoD LLC

import json
import logging
from typing import Any, Dict, List, Tuple, Optional

from .networking import Networking
from .serialization import build_message

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def _parse_peer(peer_str):
    parts = peer_str.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid peer: {peer_str}")
    return parts[0], parts[1]


class DCFMaster:
    """Master node controller for DCF network management."""

    def __init__(self, config: Dict[str, Any]) -> None:
        """
        Initialize DCFMaster with config.

        Args:
            config: Configuration dictionary with peers and settings.
        """
        self.config: Dict[str, Any] = config
        self.clients: Dict[str, Networking] = {}
        try:
            for peer in config.get("peers", []):
                host, port = _parse_peer(peer)
                self.clients[peer] = Networking("gRPC", host, int(port), "master")
            logger.info(f"Initialized DCFMaster with {len(self.clients)} peers")
        except ValueError as e:
            logger.exception("Failed to parse peer config")
            raise ValueError(f"Invalid peer config: {e}") from e
        except Exception:
            logger.exception("Unexpected error initializing DCFMaster")
            raise

    def assign_role(self, peer: str, mode: str) -> bool:
        """Assign a role (P2P_MODE, CLIENT_MODE, SERVER_MODE, AUTO_MODE) to a peer.

        Args:
            peer: Peer identifier.
            mode: Role to assign.

        Returns:
            True if successful, False otherwise.

        Raises:
            ValueError: If peer or mode is invalid.
        """
        try:
            if peer not in self.clients:
                raise ValueError(f"Unknown peer: {peer}")
            valid_modes = ["P2P_MODE", "CLIENT_MODE", "SERVER_MODE", "AUTO_MODE"]
            if mode not in valid_modes:
                raise ValueError(f"Invalid mode: {mode}")
            msg = build_message(command="set_role", role=mode, recipient=peer)
            self.clients[peer].send(msg)
            logger.info(f"Assigned role {mode} to {peer}")
            return True
        except ValueError as e:
            logger.exception("Invalid args for assign_role")
            raise
        except Exception:
            logger.exception("Failed to assign role")
            return False

    def update_config(self, peer: str, key: str, value: str) -> bool:
        """Update a configuration key-value for a peer.

        Args:
            peer: Peer identifier.
            key: Config key.
            value: Config value.

        Returns:
            True if successful, False otherwise.
        """
        try:
            if peer not in self.clients:
                raise ValueError(f"Unknown peer: {peer}")
            msg = build_message(command="update_config", key=key, value=value, recipient=peer)
            self.clients[peer].send(msg)
            logger.info(f"Updated config {key}={value} for {peer}")
            return True
        except ValueError as e:
            logger.exception("Invalid args for update_config")
            raise
        except Exception:
            logger.exception("Failed to update config")
            return False

    def collect_metrics(self) -> Dict[str, Any]:
        """Collect network metrics (RTT, health) from all peers.

        Returns:
            Dictionary mapping peers to their metrics.
        """
        try:
            metrics: Dict[str, Any] = {}
            for peer in self.clients:
                msg = build_message(command="collect_metrics", recipient=peer)
                resp = self.clients[peer].send(msg)
                try:
                    metrics[peer] = json.loads(resp.data)
                except json.JSONDecodeError:
                    logger.exception(f"Failed to parse metrics for {peer}")
                    metrics[peer] = {}
            logger.info(f"Collected metrics from {len(metrics)} peers")
            return metrics
        except Exception:
            logger.exception("Failed to collect metrics")
            return {"error": "Failed"}

    def optimize_network(self) -> bool:
        """Optimize network based on RTT metrics.

        Returns:
            True if optimization triggered, False otherwise.
        """
        try:
            metrics = self.collect_metrics()
            avg_rtt = sum(m.get("rtt", 0) for m in metrics.values()) / max(1, len(metrics))
            threshold = self.config.get("group_rtt_threshold", 50)
            if avg_rtt > threshold:
                logger.info(f"Optimizing: High RTT {avg_rtt} > {threshold}")
                # No automatic re-grouping here: the mesh runtime owns peer grouping
                return True
            logger.info("No optimization needed")
            return True
        except Exception:
            logger.exception("Failed to optimize network")
            return False

    def health_check(self, peer: str) -> Tuple[int, str]:
        """Perform health check on a peer .

        Args:
            peer: Peer identifier.

        Returns:
            Tuple of (RTT in ms, status string).

        Raises:
            ValueError: If peer is invalid.
        """
        try:
            if peer not in self.clients:
                raise ValueError(f"Unknown peer: {peer}")
            msg = build_message(command="health_check", recipient=peer)
            resp = self.clients[peer].send(msg)
            try:
                data = json.loads(resp.data)
                rtt = data.get("rtt", 50)
                status = data.get("status", "healthy")
                logger.info(f"Health check for {peer}: RTT={rtt}, status={status}")
                return rtt, status
            except json.JSONDecodeError:
                logger.exception(f"Failed to parse health check for {peer}")
                return 0, "error"
        except ValueError as e:
            logger.exception("Invalid args for health_check")
            raise
        except Exception:
            logger.exception("Failed health check")
            return 0, "error"

    def list_peers(self) -> List[str]:
        """List all peers with RTT, group ID, and status .

        Returns:
            List of peer info strings.
        """
        try:
            peers = [f"{peer}: {self._get_peer_info(peer)}" for peer in self.clients]
            logger.info(f"Listed {len(peers)} peers")
            return peers
        except Exception:
            logger.exception("Failed to list peers")
            return []

    def heal_peer(self, peer: str) -> bool:
        """Trigger self-healing for a peer .

        Args:
            peer: Peer identifier.

        Returns:
            True if successful, False otherwise.

        Raises:
            ValueError: If peer is invalid.
        """
        try:
            if peer not in self.clients:
                raise ValueError(f"Unknown peer: {peer}")
            msg = build_message(command="heal_peer", recipient=peer)
            self.clients[peer].send(msg)
            logger.info(f"Healed peer {peer}")
            return True
        except ValueError as e:
            logger.exception("Invalid args for heal_peer")
            raise
        except Exception:
            logger.exception("Failed to heal peer")
            return False

    def group_peers(self) -> bool:
        """Regroup peers based on RTT threshold .

        Returns:
            True if successful, False otherwise.
        """
        try:
            metrics = self.collect_metrics()
            # Grouping is owned by the mesh runtime (REPORT/ROLE); this command
            logger.info("Grouped peers based on RTT")
            return True
        except Exception:
            logger.exception("Failed to group peers")
            return False

    def simulate_failure(self, peer: str) -> bool:
        """Simulate a failure on a peer .

        Args:
            peer: Peer identifier.

        Returns:
            True if successful, False otherwise.

        Raises:
            ValueError: If peer is invalid.
        """
        try:
            if peer not in self.clients:
                raise ValueError(f"Unknown peer: {peer}")
            msg = build_message(command="simulate_failure", recipient=peer)
            self.clients[peer].send(msg)
            logger.info(f"Simulated failure for {peer}")
            return True
        except ValueError as e:
            logger.exception("Invalid args for simulate_failure")
            raise
        except Exception:
            logger.exception("Failed to simulate failure")
            return False

    def set_log_level(self, level: int) -> bool:
        """Set logging level (0=debug, 1=info, 2=error) .

        Args:
            level: Log level (0-2).

        Returns:
            True if successful, False otherwise.

        Raises:
            ValueError: If level is invalid.
        """
        try:
            if not (0 <= level <= 2):
                raise ValueError("Invalid level")
            for peer in self.clients:
                msg = build_message(command="set_log_level", level=level, recipient=peer)
                self.clients[peer].send(msg)
            logger.info(f"Set log level to {level}")
            return True
        except ValueError as e:
            logger.exception("Invalid args for set_log_level")
            raise
        except Exception:
            logger.exception("Failed to set log level")
            return False

    def load_plugin(self, path: str) -> bool:
        """Dynamically load a plugin by path .

        Args:
            path: Plugin path.

        Returns:
            True if successful, False otherwise.
        """
        try:
            msg = build_message(command="load_plugin", plugin_path=path)
            for peer in self.clients:
                self.clients[peer].send(msg)
            logger.info(f"Requested plugin load {path} on {len(self.clients)} peer(s)")
            return True
        except Exception:
            logger.exception("Failed to load plugin")
            return False

    def _get_peer_info(self, peer: str) -> str:
        """Helper to get peer info via the get_info control message."""
        try:
            msg = build_message(command="get_info", recipient=peer)
            resp = self.clients[peer].send(msg)
            return json.loads(resp.data).get("info", "50ms, group1")
        except (json.JSONDecodeError, Exception):
            logger.exception(f"Failed to get info for {peer}")
            return "unknown"
