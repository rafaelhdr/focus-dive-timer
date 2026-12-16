import { useNavigate } from 'react-router';
import { buildSlackAuthUrl } from '@focusdive/config';
import { useAuthStore } from "@focusdive/auth";
import { Button } from "@focusdive/ui";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { CircleCheckBig, Info } from 'lucide-react';
import { FaSlack } from 'react-icons/fa6';
import { useToast } from '@/hooks/use-toast';
import { useSlackConnectionStatus, useSlackOAuthState } from '@/hooks/useSlack';
import { rememberSlackOAuthState } from '@/utils/slackOAuthState';
import Navigation from '@/components/Navigation';
import Footer from '@/components/Footer';
import { useMe } from '@focusdive/auth';
import { Link } from 'react-router';
import IntegrationsInfoDialog from '@/components/IntegrationsInfoDialog';
import SlackConfigForm from '@/components/SlackConfigForm';
import SlackDisconnectDialog from '@/components/SlackDisconnectDialog';
import SlackPermissionsDialog from '@/components/SlackPermissionsDialog';
import { Tabs, TabsContent } from '@/components/ui/tabs';

const Integrations = () => {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { data: user } = useMe();
  const { data: slackData, isPending: isSlackPending } = useSlackConnectionStatus();
  const isSlackConnected = slackData?.is_connected ?? false;
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const slackOAuthState = useSlackOAuthState();

  const getActiveTab = () => {
    return 'slack'; // Default to slack for /integrations and /integrations/slack
  };

  const activeTab = getActiveTab();

  const handleTabChange = (value: string) => {
    if (value === 'slack') {
      navigate('/integrations/slack');
    }
  };

  const handleSlackConnect = async () => {
    try {
      const { state } = await slackOAuthState.mutateAsync({});
      rememberSlackOAuthState(state);
      window.location.href = buildSlackAuthUrl(state);
    } catch {
      toast({
        title: 'Error',
        description: 'Could not start the Slack connection. Please try again.',
        variant: 'destructive',
      });
    }
  };

  const handleSlackDisconnected = (revoked: boolean) => {
    toast(
      revoked
        ? {
            title: 'Disconnected',
            description: 'Your Slack account has been disconnected from Focus Dive.',
          }
        : {
            title: 'Disconnected here',
            description:
              'Slack could not be reached to revoke access. To revoke it there too, remove Focus Dive under Slack → Apps.',
          },
    );
  };

  return (
    <div className="min-h-screen flex flex-col bg-background transition-colors duration-300">
      <Navigation />
      
      <div className="pt-16 container max-w-4xl mx-auto p-4 flex-1">
        <header className="mb-8 text-center relative w-full">
          <div className="absolute right-0 top-0 flex items-center">
            <IntegrationsInfoDialog />
          </div>
          <h1 className="text-3xl font-bold mb-2">Integrations</h1>
          <p className="text-muted-foreground mb-4">
            Connect your accounts to enhance your focus sessions.
          </p>
        </header>

        <Tabs value={activeTab} onValueChange={handleTabChange} className="w-full">

          <TabsContent value="slack" className="mt-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FaSlack className="h-5 w-5" />
                  Slack Integration
                </CardTitle>
                <CardDescription>
                  When you start a focus session, we'll update your Slack status to let your team know you're focusing.
                </CardDescription>
              </CardHeader>

              <CardContent>
                {!isAuthenticated && (
                  <Alert className="mb-6 bg-blue-50 border-blue-200 dark:bg-blue-900/20 dark:border-blue-900">
                    <Info className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                    <AlertTitle>Authentication Required</AlertTitle>
                    <AlertDescription className="flex flex-col gap-2">
                      <p>You need to be logged in to use the integrations.</p>
                      <Link to="/login" className="self-start">
                        <Button size="sm" variant="outline" className="mt-1">
                          Go to Login
                        </Button>
                      </Link>
                    </AlertDescription>
                  </Alert>
                )}
              </CardContent>
              {isAuthenticated && <CardContent>
                {isSlackPending ? (
                  <div className="flex justify-center py-4">
                    <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
                  </div>
                ) : isSlackConnected ? (
                  <div>
                    <div className="space-y-4 mb-6">
                      <Alert className="bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-900">
                        <CircleCheckBig className="h-5 w-5 text-green-600 dark:text-green-400" />
                        <AlertTitle>Connected to Slack</AlertTitle>
                        <AlertDescription>
                          Your Slack account is connected and ready to use with Focus Dive.
                        </AlertDescription>
                      </Alert>
                    </div>
                    
                    
                    {user && (
                      <div className="flex justify-end mb-4">
                        <SlackDisconnectDialog onDisconnected={handleSlackDisconnected} />
                      </div>
                    )}
                    
                    <SlackConfigForm 
                      isConnected={!!isSlackConnected} 
                      isAuthenticated={!!user}
                    />
                  </div>
                ) : (
                  <div>
                    <div className="text-left py-4 mb-8">
                      <p className="mb-4">Connect your Slack account to enable automatic status updates.</p>
                      <div className="flex gap-2">
                        <Button 
                          onClick={handleSlackConnect} 
                          className="gap-2" 
                          disabled={!user}
                        >
                          <FaSlack className="h-4 w-4" />
                          Connect to Slack
                        </Button>
                        <SlackPermissionsDialog />
                      </div>
                      {!user && (
                        <p className="text-sm text-muted-foreground mt-3">
                          Please login to enable this integration
                        </p>
                      )}
                    </div>
                    
                    {/* Always show the SlackConfigForm, but it will be disabled if not authenticated */}
                    <SlackConfigForm 
                      isConnected={false} 
                      isAuthenticated={!!user}
                    />
                  </div>
                )}
              </CardContent>}
            </Card>
          </TabsContent>
        </Tabs>
      </div>
      
      <Footer />
    </div>
  );
};

export default Integrations;
