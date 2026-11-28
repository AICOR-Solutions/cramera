"""
What the plan builder offers a plugin and a goal editor: its saved plans, the configured
robot profile, the object catalogue, the identifier registry and the page opening a plan.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from typing_extensions import Mapping, Optional, Self

from cramera.plugins import PluginContext
from cramera_plan_builder.plans import PlanStore
from cramera_plan_builder.profiles import ConfiguredProfile
from cramera_plan_builder.storage import PlanBuilderStorage
from cramera_protocol.object_library import ObjectCatalog
from cramera_protocol.plan_builder import (
    PlanBuilderFile,
    PlanBuilderName,
    PlanBuilderPageParameter,
)
from cramera_protocol.registry import Registry
from cramera_protocol.robot_profile import RobotProfileVariable
from cramera_protocol.viewer import ViewerRoute

# %% services


@dataclass(frozen=True)
class PlanBuilderServices:
    """
    What the plan builder offers a plugin.
    """

    plans: PlanStore
    """
    The plan builder's saved plans.
    """

    profile: ConfiguredProfile
    """
    The configured robot profile, which may be none.
    """

    profile_path: Optional[Path]
    """
    The robot profile's file, which its templates and simulated scene are read relative
    to, or None.
    """

    objects: ObjectCatalog
    """
    What the object libraries say about the object models.
    """

    registry: Registry
    """
    The robots and actions the installed packages declare.
    """

    @classmethod
    def of(cls, context: PluginContext, environment: Mapping[str, str]) -> Self:
        """
        :param context: What the viewer gives the plugin.
        :param environment: The process environment, which names the robot profile and
            the object libraries.
        :return: The services the plan builder of this viewer uses.
        """
        configured = environment.get(RobotProfileVariable.PROFILE)
        return cls(
            plans=PlanStore(PlanBuilderStorage.of(context.locations, environment).plans),
            profile=ConfiguredProfile.of_environment(environment),
            profile_path=None if configured is None else Path(configured).expanduser(),
            objects=ObjectCatalog.from_environment(environment),
            registry=Registry.installed(),
        )

    @staticmethod
    def plan_builder_page(plan: str) -> str:
        """
        :param plan: A saved plan's identity.
        :return: The address of the plan builder's page opening it.
        """
        return (
            f"{ViewerRoute.PLUGIN_FILES}{PlanBuilderName.PLUGIN}/{PlanBuilderFile.PAGE}"
            f"?{PlanBuilderPageParameter.PLAN}={plan}"
        )
